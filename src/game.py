"""Sessione di gioco (single player e coop umano + AI) sul nucleo World.

Le regole stanno tutte in `src.sim.world.World`: Game chiede le azioni
all'InputManager (tastiera/gamepad) o a una politica e alla rete della nave
AI, avanza il mondo a passo fisso con World.step e passa gli eventi del
passo ai listener: renderer ed effetti (src/gfx/view.py), audio
(src/sounds.py GameAudio), messaggi e hit-stop. Il tempo della partita e'
solo quello del World (tick): pausa e hit-stop non chiamano World.step,
quindi tutti i timer di gioco restano fermi.

Game non ha un proprio ciclo ne' legge eventi pygame: la scena di gioco
(src/scenes/gameplay.py) gli passa il tempo trascorso (`update(dt_ms)`) e
le azioni (`_on_actions`) e lo disegna (`draw(surface)`); l'App fa il solo
flip. Game over, risultati, nome e classifica sono scene (src/scenes/results.py).

Campagna (`mode='campaign'`, M6): il World usa lo StageDirector dello stage
`stage` dal checkpoint `section` ('start' o 'boss') con il `loadout` portato
dallo stage prima. Game reagisce agli eventi della campagna: all'avviso del
boss salva il loadout del checkpoint "boss" (`checkpoint_loadout`) e rallenta
lo sfondo (arena, `set_scroll_scale(0.3)`); all'ingresso chiede il brano del
boss (`music`, che la scena applica); a fine stage (`world.cleared`) si
ferma come al game over e la scena passa alla schermata di fine stage.
`continue_run()` riparte dall'ultimo checkpoint con il punteggio azzerato.
Niente coop ne' registrazione delle sessioni nella campagna.
"""

import inspect

import pygame
from settings import FPS
from src import display
from src import input as inp
from src import strings as S
from src.gfx.view import WorldView, POWERUP_COLORS
from src.scores import load_scores, table_key
from src.sounds import GameAudio
from src.ai.controller import NetworkController, decode_actions
from src.sim.obs import OBS_VERSION
from src.sim.world import World, MS_PER_FRAME
from src.sim.stage_director import Loadout
from src.ui import hud as hud_mod
from src import palette as pal

C = pal.COLORS

# Passo fisso: update() esegue _update(1.0) ogni MS_PER_FRAME ms di tempo reale
# (lo stesso passo virtuale di GameEnv), al massimo MAX_SIM_STEPS volte per frame
MAX_SIM_STEPS = 5

# Hit-stop: passi di simulazione saltati quando la nave umana perde una vita
HITSTOP_STEPS = 5
# Morte di un boss: fermo immagine e poi rallentatore a meta' velocita'
# (passi di _advance; il World salta passi interi, come nell'hit-stop)
BOSS_HITSTOP_STEPS = 8
BOSS_SLOWMO_STEPS = 60

# Indici delle navi nel World
HUMAN_SHIP = 0
AI_SHIP = 1

NAME_MAX_LEN = 10

PICKUP_TEXT_SECONDS = 1.4
TOAST_SECONDS = 3.0
ARENA_SCROLL = 0.3          # scorrimento dello sfondo durante i boss


def _world_accepts(name):
    """True se World accetta il parametro `name` (difficolta' dal director, M3)."""
    try:
        return name in inspect.signature(World.__init__).parameters
    except (TypeError, ValueError):
        return False


class Game:
    def __init__(self, screen=None, record_for_ai=False, coop_ai=False, sound=None,
                 input_manager=None, view=None, seed=None, difficulty="normal",
                 demo=False, mode="endless", stage=1, section="start", loadout=None):
        """Partita su un World a 1 nave (umano) o 2 (umano + AI in coop).

        `sound`: AudioManager (o un finto con play/play_music/stop_music/
        pause/resume/update/events); `input_manager` e `view` iniettabili
        (test headless, politica della demo); `seed`: seed della prima
        partita (None = casuale, salvato nella sessione); `difficulty`
        passata al World se la supporta (altrimenti la classifica resta
        quella 'normal'); `demo`: la nave 0 e' guidata da una politica
        (attract mode, WATCH AI PLAY): niente classifica ne' registrazione.
        """
        size = display.LOGICAL_SIZE
        if screen is not None and screen.get_size() == size:
            self.logical = screen
        else:
            self.logical = pygame.Surface(size)
        self.screen = screen
        self._sim_acc_ms = 0.0  # tempo reale non ancora simulato (ms)
        self.running = True     # False: la sessione chiede di tornare al menu
        self.paused = False
        self.slowmo = 0   # passi di rallentatore rimasti (morte di un boss)
        self.hitstop = 0  # passi di simulazione ancora da saltare
        self.game_over = False
        self.game_over_steps = 0  # passi (di soli effetti) dopo il game over
        self.mode = mode
        self.demo = demo
        self.difficulty = difficulty
        self.difficulty_applied = _world_accepts("difficulty")
        self.campaign = mode == "campaign"
        if self.campaign:
            from src.content.stages import get_stage
            coop_ai = False
            record_for_ai = False
            self.stage = get_stage(stage)
        else:
            self.stage = None
        self.section = section
        self.loadout = loadout
        # Campagna: loadout al checkpoint del boss, brano richiesto, fine stage
        self.checkpoint_loadout = None
        self.music = self.stage.music if self.campaign else None
        self.stage_cleared = False
        self.clear_steps = 0
        self.warning_timer = 0.0
        self.warning_name = ""
        self.clear_info = None

        self.input = input_manager if input_manager is not None else inp.InputManager()
        self.view = view if view is not None else WorldView()
        # Endless: la musica segue il bioma; le altre modalita' la lasciano
        # alla scena (e ai brani dei boss)
        self.audio = GameAudio(sound, human=HUMAN_SHIP,
                               music="biome" if mode == "endless" else None)
        self.flashes = True     # False con i flash ridotti (vignetta fissa)

        # Testo del pickup vicino alla nave (testo, colore, timer in s di gioco)
        self.powerup_msg = ""
        self.powerup_msg_color = C["n7"]
        self.powerup_msg_timer = 0.0
        self.powerup_msg_pos = (0, 0)

        # Registrazione sessione per AI (seed + input per tick)
        self.recorder = None
        if record_for_ai and not demo:
            from src.human_recorder import HumanRecorder
            self.recorder = HumanRecorder()

        # Modalita' coop con AI: la nave AI e' la nave 1 del World, guidata
        # dalla rete tramite NetworkController (stessa decodifica del training)
        self.coop_ai = coop_ai
        self.ai_net = None
        self.ai_controller = None
        self.ai_dead_msg_timer = 0.0
        self.ai_error_msg_timer = 0.0
        self._make_world(2 if coop_ai else 1, seed)
        if coop_ai and not self._load_ai_genome():
            # Genoma illeggibile o incompatibile: si gioca senza nave AI
            # (come dopo "AI DOWN"), con un avviso a schermo
            self.coop_ai = False
            self._make_world(1, seed)
            self.ai_error_msg_timer = 5.0

        table_difficulty = difficulty if self.difficulty_applied else "normal"
        self.table = table_key(mode, table_difficulty, "coop" if self.coop_ai else "solo")
        self._load_hi_score()
        self._start_recording()
        self.input.clear_pulses()

    def _make_world(self, n_ships, seed=None):
        """Crea il World (nave 0 da input, nave 1 da rete) e gli alias.

        Gli alias (player, gruppi, level_manager) sono gli stessi oggetti del
        World. Il World raccoglie gli eventi per i listener (listen=True):
        non cambia la partita.
        """
        kwargs = {"difficulty": self.difficulty} if self.difficulty_applied else {}
        # Missile e bomba dell'umano arrivano come impulsi (pulse_inputs); la
        # nave 0 di una demo e' guidata da una politica come una rete
        pulses = (not self.demo, False)[:n_ships]
        if self.campaign:
            kwargs.update(mode="campaign", stage=self.stage.number, section=self.section,
                          loadout=self.loadout)
        self.world = World(n_ships=n_ships, pulse_inputs=pulses, seed=seed, listen=True,
                           **kwargs)
        human = self.world.ships[HUMAN_SHIP]
        self.player = human.player
        self.bullets = human.bullets
        self.missiles = human.missiles
        self.enemies = self.world.enemies
        self.asteroids = self.world.asteroids
        self.powerups = self.world.powerups
        self.enemy_bullets = self.world.enemy_bullets
        self.level_manager = self.world.level_manager
        if n_ships > AI_SHIP:
            ai = self.world.ships[AI_SHIP]
            self.ai_ship = ai
            self.ai_player = ai.player
        else:
            self.ai_ship = None
            self.ai_player = None
        self.view.reset(**({"biome": self.stage.biome} if self.campaign else {}))
        self._setup_view()

    def _setup_view(self):
        """Sfondo della partita: bioma fisso dello stage (campagna) o rotazione,
        scorrimento normale (un'arena precedente l'aveva rallentato)."""
        bg = getattr(self.view, "background", None)
        if bg is None:
            return
        if self.campaign and hasattr(bg, "fixed"):
            bg.fixed(self.stage.biome, fade=False)
        if hasattr(bg, "set_scroll_scale"):
            bg.set_scroll_scale(1.0)
            bg.scale = 1.0

    @property
    def score(self):
        """Punteggio condiviso della partita (World.score)."""
        return self.world.score

    def _load_hi_score(self):
        scores = load_scores(self.table)
        self.hi_score = scores[0]["score"] if scores else 0
        # new_record solo nelle partite che vanno in classifica
        self.audio.hi_score = 0 if self.demo else self.hi_score

    def _start_recording(self):
        """Nuova sessione del recorder con il seed della partita."""
        if self.recorder is not None:
            self.recorder.start(self.world.seed)

    # ── tempo ──

    def update(self, dt_ms):
        """Avanza la sessione di `dt_ms` ms reali (passi fissi del World)."""
        self._run_steps(self._sim_steps(dt_ms))

    def reset_clock(self):
        """Azzera l'accumulatore (ripresa dalla pausa): niente recupero di tempo."""
        self._sim_acc_ms = 0.0

    def _sim_steps(self, elapsed_ms: float) -> int:
        """Numero di passi _update(1.0) da eseguire per un frame di elapsed_ms.

        Accumula il tempo reale e ne consuma MS_PER_FRAME per passo, così le
        entità si muovono come nel training (GameEnv usa dt = 1.0 a frame).
        Oltre MAX_SIM_STEPS passi per frame il tempo in eccesso si scarta
        (stalli, finestra trascinata): il gioco rallenta invece di far saltare
        le entità attraverso i bersagli.
        """
        self._sim_acc_ms += elapsed_ms
        steps = int(self._sim_acc_ms // MS_PER_FRAME)
        if steps > MAX_SIM_STEPS:
            self._sim_acc_ms = 0.0
            return MAX_SIM_STEPS
        self._sim_acc_ms -= steps * MS_PER_FRAME
        return steps

    def _run_steps(self, steps):
        """I passi di un frame: niente in pausa, solo effetti dopo il game over."""
        for _ in range(steps):
            if self.paused or not self.running:
                break
            if self.game_over:
                # Mondo fermo: finiscono solo esplosioni e particelle
                self.view.idle_step()
                self.game_over_steps += 1
                continue
            if self.stage_cleared:
                self.view.idle_step()
                self.clear_steps += 1
                continue
            self._advance()

    def _advance(self):
        """Un passo di simulazione, o un passo di hit-stop (mondo fermo)."""
        if self.hitstop > 0:
            self.hitstop -= 1
            return
        if self.slowmo > 0:
            self.slowmo -= 1
            if self.slowmo % 2:
                return
        self._update(1.0)

    # ── azioni ──

    def _on_actions(self, actions, event=None):
        """Azioni di sessione: PAUSE mette e toglie la pausa.

        In pausa UI_BACK chiede l'uscita (running = False); la scena di
        pausa (src/scenes/pause.py) di norma gestisce lei l'input.
        """
        if self.game_over:
            return
        if self.paused:
            if inp.UI_BACK in actions:
                self.running = False
            elif inp.PAUSE in actions or inp.UI_CONFIRM in actions:
                self.set_paused(False)
            return
        if inp.PAUSE in actions:
            self.set_paused(True)

    def set_paused(self, paused):
        """Pausa: il World non avanza (timer congelati), effetti sospesi e
        musica attenuata (pause_in / pause_out)."""
        if paused == self.paused or self.game_over:
            return
        self.paused = paused
        if paused:
            self.input.clear_pulses()
            self.audio.pause()
        else:
            # Missile e bomba premuti nei menu di pausa (B del gamepad chiude
            # la pausa ed e' anche BOMB) non devono scattare alla ripresa
            self.input.clear_pulses()
            self.audio.resume()
            self.reset_clock()

    def quit(self):
        """Fine della sessione (torna al menu): la musica sfuma."""
        self.running = False
        if self.paused:
            self.audio.resume(sound=False)
            self.paused = False
        self.audio.stop_music()

    # ── passo ──

    def _update(self, dt: float):
        world = self.world
        # Azioni del passo: umano dall'InputManager (consuma gli impulsi),
        # nave AI dalla rete sullo stato di fine passo precedente
        human_actions = self.input.game_actions()
        actions = [human_actions]
        if self.coop_ai:
            actions.append(self._ai_actions())
        # Il recorder salva esattamente le azioni che riceve il World
        if self.recorder is not None:
            self.recorder.record(human_actions)

        # Timer visivi in secondi di gioco (fermi in pausa e hit-stop)
        if self.powerup_msg_timer > 0:
            self.powerup_msg_timer -= dt / FPS
        if self.ai_dead_msg_timer > 0:
            self.ai_dead_msg_timer -= dt / FPS
        if self.ai_error_msg_timer > 0:
            self.ai_error_msg_timer -= dt / FPS
        if self.warning_timer > 0:
            self.warning_timer -= dt / FPS

        done = world.step(actions, dt)

        # Listener: effetti e renderer, audio, messaggi e hit-stop
        self.view.step(world)
        self.audio.on_events(world.events, lives=world.ships[HUMAN_SHIP].player.lives,
                             score=world.score)
        self._react(world.events)

        if done:
            self._trigger_game_over()
        elif world.cleared and not self.stage_cleared:
            self._trigger_stage_clear()

    def _react(self, events):
        """Messaggi e hit-stop dagli eventi del passo."""
        for etype, x, y, ship, data in events:
            if etype == 'pickup_collected':
                if ship == HUMAN_SHIP and data['ptype'] != 'missile':
                    self._show_powerup_msg(data['ptype'], data['level'], x, y)
            elif etype == 'ship_hit':
                if ship == HUMAN_SHIP and data['lives'] > 0:
                    self.hitstop = HITSTOP_STEPS
            elif etype == 'ship_eliminated':
                if ship == AI_SHIP:
                    self.ai_dead_msg_timer = TOAST_SECONDS
            elif self.campaign:
                self._react_campaign(etype, data)

    def _react_campaign(self, etype, data):
        """Checkpoint, arena e musica dagli eventi della campagna."""
        bg = getattr(self.view, "background", None)
        if etype == 'boss_warning':
            from src.content.bosses import BOSSES
            self.warning_timer = max(1.5, data.get('ticks', 180) / FPS)
            self.warning_name = BOSSES[data['boss']].name
            if data.get('final', True):
                # Checkpoint prima del boss: la nave com'e' ora
                self.checkpoint_loadout = Loadout.from_world(self.world)
            if bg is not None and hasattr(bg, "set_scroll_scale"):
                bg.set_scroll_scale(ARENA_SCROLL)
        elif etype == 'boss_spawn':
            final = data.get('final', True)
            self.music = self.stage.boss_music if final else "boss"
        elif etype == 'boss_death':
            if not data.get('escaped'):
                self.hitstop = BOSS_HITSTOP_STEPS
                self.slowmo = BOSS_SLOWMO_STEPS
            if self.world.director.phase == "waves":
                # boss di meta' stage: si torna allo stage
                self.music = self.stage.music
                if bg is not None and hasattr(bg, "set_scroll_scale"):
                    bg.set_scroll_scale(1.0)

    def _trigger_stage_clear(self):
        """Fine stage: il mondo si ferma (restano gli effetti), la scena passa
        alla schermata di fine stage dopo qualche secondo."""
        self.stage_cleared = True
        self.clear_steps = 0
        self.input.clear_pulses()
        info = {}
        for etype, _x, _y, _ship, data in self.world.events:
            if etype == 'stage_clear':
                info = dict(data)
        self.clear_info = info
        self.audio.stop_music(600)

    def _trigger_game_over(self):
        """Attiva il game over (una volta per partita) e salva la sessione."""
        if self.game_over:
            return
        self.game_over = True
        self.game_over_steps = 0
        self.input.clear_pulses()
        self.audio.stop_music(1500)

        # Salva sessione registrata per AI
        if self.recorder is not None:
            self.recorder.save_session(self.score)

    def _show_powerup_msg(self, ptype: str, level: int, x=None, y=None):
        """Testo di raccolta del potenziamento vicino alla nave."""
        name = S.POWERUP_NAMES.get(ptype, ptype.upper())
        self.powerup_msg = S.HUD_PICKUP.format(name=name, level=level)
        self.powerup_msg_color = POWERUP_COLORS.get(ptype, C["n7"])
        self.powerup_msg_timer = PICKUP_TEXT_SECONDS
        r = self.player.rect
        self.powerup_msg_pos = (r.centerx if x is None else int(x), r.top if y is None else int(y))

    # ── riepilogo ──

    def summary(self):
        """Dati della partita per la schermata dei risultati."""
        ship = self.world.ships[HUMAN_SHIP]
        shots = ship.shots_fired
        extra = {}
        if self.campaign:
            d = self.world.director
            extra = {"stage": self.stage.number, "stage_name": self.stage.name,
                     "bosses": list(d.bosses), "cleared": self.stage_cleared,
                     "clear": dict(self.clear_info or {})}
        return {**extra,
            "score": self.score,
            "level": self.level_manager.level,
            "seconds": self.world.tick / FPS,
            "kills": ship.total_kills,
            "accuracy": (ship.shots_hit / shots) if shots else None,
            "lives_lost": ship.lives_lost,
            "coop": self.coop_ai,
            "mode": self.mode,
            "difficulty": self.difficulty,
            "table": self.table,
            "hi_score": self.hi_score,
        }

    # ── disegno ──

    def hud_state(self):
        """HudState della partita (adattatore di src/ui/hud.py)."""
        pickup = None
        if self.powerup_msg_timer > 0:
            age = 1.0 - self.powerup_msg_timer / PICKUP_TEXT_SECONDS
            x, y = self.powerup_msg_pos
            pickup = hud_mod.PickupText(self.powerup_msg, self.powerup_msg_color, x, y, age)
        toast = None
        if self.ai_dead_msg_timer > 0:
            toast = S.HUD_ALLY_DOWN
        elif self.ai_error_msg_timer > 0:
            toast = S.HUD_NO_GENOME
        glyph = getattr(self.input, "glyph", None)
        return hud_mod.hud_state(
            self.world, self.hi_score, pickup=pickup, toast=toast,
            recording=self.recorder is not None, demo=self.demo,
            missile_glyph=glyph(inp.MISSILE) if glyph else "M",
            bomb_glyph=glyph(inp.BOMB) if glyph else "B",
            flashes=self.flashes,
            high_contrast=getattr(self.view, "high_contrast", False),
        )

    def draw(self, surface):
        """Frame della partita (mondo, effetti, HUD) su `surface` 640x360."""
        state = self.hud_state()
        # lastre dell'HUD sotto gli sprite, testo e icone sopra il bloom
        self.view.draw(surface, self.world, overlay=lambda s: self._overlay(s, state),
                       under=lambda s: hud_mod.draw_hud_under(s, state))

    def _draw(self):
        """Disegna sulla surface logica della sessione (test, screenshot)."""
        self.draw(self.logical)

    def _overlay(self, surf, state):
        """HUD e scritte sopra la scena (dopo il bloom: testo nitido)."""
        from src.ui import text as T
        hud_mod.draw_hud(surf, state, under=False)
        cx, cy = surf.get_width() // 2, surf.get_height() // 2
        lm = self.level_manager
        if lm.levelup_timer > 0 and (int(lm.levelup_timer * 6) % 2 == 0 or lm.levelup_timer < 1.5):
            T.draw(surf, (cx, cy - 50), S.HUD_LEVEL_UP.format(level=lm.level), C["ye3"], "big",
                   align="center", outline=True)
        if self.game_over:
            T.draw(surf, (cx, cy - 8), S.GAME_OVER, C["rd3"], "big", align="center", outline=True)
        elif self.stage_cleared:
            T.draw(surf, (cx, cy - 8), S.STAGE_CLEAR_BANNER, C["ye3"], "big", align="center",
                   outline=True)
        elif self.warning_timer > 0:
            # Avviso del boss: fascia lampeggiante con il nome
            if int(self.warning_timer * 4) % 2 == 0:
                band = pygame.Rect(0, cy - 22, surf.get_width(), 36)
                surf.fill(C["rd1"], band)
                pygame.draw.line(surf, C["rd3"], band.topleft, band.topright)
                pygame.draw.line(surf, C["rd3"], band.bottomleft, band.bottomright)
                T.draw(surf, (cx, cy - 18), S.BOSS_WARNING, C["rd3"], "big", align="center")
                T.draw(surf, (cx, cy + 2), self.warning_name, C["n7"], align="center")

    # ── AI Coop ──

    def _load_ai_genome(self) -> bool:
        """Carica il miglior genoma NEAT per la nave AI.

        Ritorna False (e stampa l'errore in console) se ai/best_genome.pkl
        manca, è corrotto o non è compatibile con la config o con
        l'osservazione attuale: la coop non deve crashare.
        """
        import pickle
        import neat
        from src.neat_trainer import CONFIG_PATH, BEST_GENOME_PATH, compile_network
        try:
            config = neat.Config(
                neat.DefaultGenome, neat.DefaultReproduction,
                neat.DefaultSpeciesSet, neat.DefaultStagnation, CONFIG_PATH,
            )
            with open(BEST_GENOME_PATH, 'rb') as f:
                genome = pickle.load(f)
            # Un genoma allenato su un altro layout dell'osservazione gira
            # (stesse chiavi di input) ma legge valori con un altro significato
            obs_version = getattr(genome, 'obs_version', 1)
            if obs_version != OBS_VERSION:
                raise ValueError(f"genoma per l'osservazione v{obs_version}, attuale v{OBS_VERSION}")
            # Rete compilata: funzione obs -> output (stessi valori di activate)
            net = compile_network(genome, config)
            # Prova su un'osservazione reale: alcune incompatibilità emergono
            # solo eseguendo la rete
            if len(net(self._get_ai_observation())) != config.genome_config.num_outputs:
                raise ValueError("numero di output diverso dalla config")
        except Exception as e:
            # pickle e neat possono sollevare quasi ogni tipo di eccezione
            # (UnpicklingError, EOFError, AttributeError, KeyError, ...)
            print(f"Genoma AI non caricabile ({BEST_GENOME_PATH}): {e!r}")
            return False
        self.ai_net = net
        self.ai_controller = NetworkController(net)
        return True

    def _get_ai_observation(self):
        """Osservazione per la rete AI (World.observation, come in GameEnv)."""
        return self.world.observation(AI_SHIP)

    # Decodifica unica degli output della rete (src/ai/controller.py)
    _decode_ai_actions = staticmethod(decode_actions)

    def _ai_actions(self):
        """Azioni della nave AI per il prossimo passo (None se eliminata).

        La rete vede lo stato di fine passo precedente, come in GameEnv.step:
        poi World.step la muove e la fa sparare prima del resto del mondo.
        """
        if self.ai_ship is None or self.ai_ship.eliminated:
            return None
        return self.ai_controller(self._get_ai_observation())

    def continue_run(self, seed=None):
        """Continue della campagna: dall'ultimo checkpoint, punteggio a 0.

        Il checkpoint e' "boss" se l'avviso del boss e' gia' arrivato (con la
        nave di quel momento), altrimenti l'inizio dello stage; vite, scudo e
        bombe tornano pieni.
        """
        base = self.checkpoint_loadout
        self.section = "boss" if base is not None else "start"
        base = base or self.loadout or Loadout()
        self.loadout = base.copy(score=0, lives=None, bombs=None, shield=None, missed=True,
                                 extra_lives=0)
        self._make_world(1, seed)
        self._restart(seed, reset_world=False)
        if self.section == "boss":
            self.checkpoint_loadout = self.loadout

    def restart_stage(self, seed=None):
        """Restart dalla pausa nella campagna: dall'ultimo checkpoint, senza
        consumare continue.

        Dopo l'avviso del boss si riparte dal checkpoint "boss" con la nave e
        il punteggio di quel momento (`checkpoint_loadout`), altrimenti
        dall'inizio dello stage con il loadout di partenza.
        """
        base = self.checkpoint_loadout
        if base is not None and self.section != "boss":
            self.section = "boss"
            self.loadout = base
            self._make_world(1, seed)
            self._restart(seed, reset_world=False)
            self.checkpoint_loadout = base
        else:
            self._restart(seed)

    def _restart(self, seed=None, reset_world=True):
        """Ricomincia il gioco: nuova partita del World e stato della sessione."""
        if reset_world:
            self.world.reset(seed)
        self.view.reset(**({"biome": self.stage.biome} if self.campaign else {}))
        self._setup_view()
        if self.campaign:
            self.music = self.stage.music
            self.stage_cleared = False
            self.clear_steps = 0
            self.warning_timer = 0.0
            self.clear_info = None
            if self.section == "start":
                self.checkpoint_loadout = None
        self.powerup_msg_timer = 0.0
        self.game_over = False
        self.game_over_steps = 0
        if self.paused:
            self.audio.resume(sound=False)
        self.paused = False
        self.running = True
        self.hitstop = 0
        self.slowmo = 0
        self.ai_dead_msg_timer = 0.0
        self.input.clear_pulses()
        self._load_hi_score()
        self._start_recording()
        if not self.campaign:
            self.audio.start_music()
        self.reset_clock()
