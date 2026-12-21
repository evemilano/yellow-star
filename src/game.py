"""Partita giocabile (single player e coop umano + AI) sul nucleo World.

Le regole stanno tutte in `src.sim.world.World`: Game chiede le azioni
all'InputManager (tastiera/gamepad) e alla rete della nave AI, avanza il
mondo a passo fisso con World.step e passa gli eventi del passo ai listener:
renderer ed effetti (src/gfx/view.py), audio (src/sounds.py GameAudio),
messaggi e hit-stop. Il tempo della partita e' solo quello del World (tick):
pausa e hit-stop non chiamano World.step, quindi tutti i timer di gioco
restano fermi.
"""

import pygame
from settings import FPS
from src import display
from src import input as inp
from src.gfx.view import WorldView, POWERUP_COLORS
from src.scores import load_scores, save_score, table_key
from src.sounds import GameAudio
from src.ai.controller import NetworkController, decode_actions
from src.sim.obs import OBS_VERSION
from src.sim.world import World, MS_PER_FRAME
from src import palette as pal

C = pal.COLORS

# Passo fisso: Game.run esegue _update(1.0) ogni MS_PER_FRAME ms di tempo reale
# (lo stesso passo virtuale di GameEnv), al massimo MAX_SIM_STEPS volte per frame
MAX_SIM_STEPS = 5

# Hit-stop: passi di simulazione saltati quando la nave umana perde una vita
HITSTOP_STEPS = 5

# Indici delle navi nel World
HUMAN_SHIP = 0
AI_SHIP = 1

NAME_MAX_LEN = 10


class Game:
    def __init__(self, screen=None, record_for_ai=False, coop_ai=False, sound=None,
                 input_manager=None, view=None, seed=None):
        """Partita su un World a 1 nave (umano) o 2 (umano + AI in coop).

        `sound`: AudioManager (o un finto con play/play_music/stop_music/
        pause/resume/update/events) al posto di quello condiviso;
        `input_manager` e `view` iniettabili (test headless); `seed`: seed
        della prima partita (None = casuale, salvato nella sessione).
        """
        if screen is None:
            pygame.init()
            screen = display.set_mode()
        self.screen = screen
        self.logical = screen if screen.get_size() == display.LOGICAL_SIZE else \
            pygame.Surface(display.LOGICAL_SIZE, 0, screen)
        self.clock = pygame.time.Clock()
        self._sim_acc_ms = 0.0  # tempo reale non ancora simulato (ms)
        self.running = True
        self.paused = False
        self.hitstop = 0  # passi di simulazione ancora da saltare
        self.game_over = False
        self.game_over_phase = 0  # 0=gioco, 1=inserimento nome, 2=classifica
        self.player_name = ""
        self.high_scores: list[dict] = []
        self.player_rank = -1
        self.cursor_blink = 0

        self.input = input_manager if input_manager is not None else inp.InputManager()
        self.view = view if view is not None else WorldView()
        self.audio = GameAudio(sound, human=HUMAN_SHIP)

        # Notifica raccolta power-up (testo, colore, timer in secondi di gioco)
        self.powerup_msg = ""
        self.powerup_msg_color = C["n7"]
        self.powerup_msg_timer = 0.0

        # Registrazione sessione per AI (seed + input per tick)
        self.recorder = None
        if record_for_ai:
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

        self.table = table_key("endless", "normal", "coop" if self.coop_ai else "solo")
        self._load_hi_score()
        self._start_recording()

    def _make_world(self, n_ships, seed=None):
        """Crea il World (nave 0 da input, nave 1 da rete) e gli alias.

        Gli alias (player, gruppi, level_manager) sono gli stessi oggetti del
        World. Il World raccoglie gli eventi per i listener (listen=True):
        non cambia la partita.
        """
        # Missile e bomba dell'umano arrivano come impulsi (pulse_inputs)
        self.world = World(n_ships=n_ships, pulse_inputs=(True, False)[:n_ships],
                           seed=seed, listen=True)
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
        self.view.reset()

    @property
    def score(self):
        """Punteggio condiviso della partita (World.score)."""
        return self.world.score

    def _load_hi_score(self):
        scores = load_scores(self.table)
        self.hi_score = scores[0]["score"] if scores else 0

    def _start_recording(self):
        """Nuova sessione del recorder con il seed della partita."""
        if self.recorder is not None:
            self.recorder.start(self.world.seed)

    # ── ciclo ──

    def run(self):
        self.audio.start_music()
        self._start_clock()
        try:
            while self.running:
                steps = self._sim_steps(self.clock.tick(FPS))
                self._handle_events()
                self._run_steps(steps)
                self.audio.update()
                self._draw()
        finally:
            # Uscita verso il menu (pausa + ESC o chiusura): la musica della
            # partita sfuma
            self.audio.stop_music()
            if self.paused:
                self.audio.resume()

    def _start_clock(self):
        """Azzera Clock e accumulatore (avvio e ripresa dalla pausa).

        Senza questo reset il primo frame recupererebbe il tempo passato
        fuori dal ciclo con MAX_SIM_STEPS passi. I timer di gioco sono in
        passi del World (tempo virtuale).
        """
        self.clock.tick()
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
                continue
            self._advance()

    def _advance(self):
        """Un passo di simulazione, o un passo di hit-stop (mondo fermo)."""
        if self.hitstop > 0:
            self.hitstop -= 1
            return
        self._update(1.0)

    # ── input ──

    def _handle_events(self):
        """Eventi del frame: azioni dell'InputManager e stati della partita.

        Missile e bomba diventano impulsi dell'InputManager: li consuma il
        primo passo successivo (con il passo fisso un frame puo' eseguire 0,
        1 o piu' passi). Sparo e movimento si leggono a ogni passo.
        """
        inp_mgr = self.input
        inp_mgr.begin_frame()
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
                continue
            actions = inp_mgr.handle_event(event)
            self._on_actions(actions, event)
        inp_mgr.poll_stick_navigation()

    def _on_actions(self, actions, event=None):
        """Transizioni di stato per le azioni premute con un evento."""
        if inp.UI_FULLSCREEN in actions:
            display.toggle_fullscreen()
            return

        if self.game_over:
            if self.game_over_phase == 1:
                # ── Fase 1: inserimento nome ──
                if inp.UI_CONFIRM in actions and self.player_name:
                    self.player_rank = save_score(self.player_name, self.score, self.table)
                    self.high_scores = load_scores(self.table)
                    self.game_over_phase = 2
                elif inp.UI_BACK in actions:
                    self.running = False
                elif event is not None and event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_BACKSPACE:
                        self.player_name = self.player_name[:-1]
                    else:
                        ch = getattr(event, "unicode", "")
                        if ch and ch.isprintable() and len(self.player_name) < NAME_MAX_LEN:
                            self.player_name += ch
            elif self.game_over_phase == 2:
                # ── Fase 2: classifica -> restart o menu ──
                if inp.UI_CONFIRM in actions:
                    self._restart()
                elif inp.UI_BACK in actions:
                    self.running = False
            return

        if self.paused:
            # ESC dalla pausa torna al menu, P (o Start, o Invio) riprende
            if inp.UI_BACK in actions:
                self.running = False
            elif inp.PAUSE in actions or inp.UI_CONFIRM in actions:
                self.set_paused(False)
            return

        if inp.PAUSE in actions:
            self.set_paused(True)

    def set_paused(self, paused):
        """Pausa: il World non avanza (timer congelati), audio sospeso."""
        if paused == self.paused or self.game_over:
            return
        self.paused = paused
        if paused:
            self.input.clear_pulses()
            self.audio.pause()
        else:
            self.audio.resume()
            self._start_clock()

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

        done = world.step(actions, dt)

        # Listener: effetti e renderer, audio, messaggi e hit-stop
        self.view.step(world)
        self.audio.on_events(world.events)
        self._react(world.events)

        if done:
            self._trigger_game_over()

    def _react(self, events):
        """Messaggi e hit-stop dagli eventi del passo."""
        for etype, _x, _y, ship, data in events:
            if etype == 'pickup_collected':
                if ship == HUMAN_SHIP and data['ptype'] != 'missile':
                    self._show_powerup_msg(data['ptype'], data['level'])
            elif etype == 'ship_hit':
                if ship == HUMAN_SHIP and data['lives'] > 0:
                    self.hitstop = HITSTOP_STEPS
            elif etype == 'ship_eliminated':
                if ship == AI_SHIP:
                    self.ai_dead_msg_timer = 3.0

    def _trigger_game_over(self):
        """Attiva il game over (una volta per partita) e salva la sessione."""
        if self.game_over:
            return
        self.game_over = True
        self.game_over_phase = 1
        self.input.clear_pulses()
        self.audio.stop_music(1500)

        # Salva sessione registrata per AI
        if self.recorder is not None:
            self.recorder.save_session(self.score)

    _POWERUP_NAMES = {
        "engine": "ENGINE",
        "weapon": "WEAPON",
        "shield": "SHIELD",
        "bomb": "BOMB",
    }

    def _show_powerup_msg(self, ptype: str, level: int):
        """Mostra notifica di raccolta power-up."""
        name = self._POWERUP_NAMES.get(ptype, ptype.upper())
        self.powerup_msg = f"+{name} LV.{level}"
        self.powerup_msg_color = POWERUP_COLORS.get(ptype, C["n7"])
        self.powerup_msg_timer = 2.0

    # ── disegno ──

    def _draw(self):
        target = self.logical
        self.view.draw(target, self.world, overlay=self._overlay)
        display.present(self.screen, target)
        pygame.display.flip()

    def _overlay(self, surf):
        """HUD e schermate sopra la scena (dopo il bloom: testo nitido)."""
        view = self.view
        big, small = view.big, view.small
        shadow = C["n0"]
        view.draw_hud(surf, self.world, self.hi_score)
        cx, cy = surf.get_width() // 2, surf.get_height() // 2

        if self.powerup_msg_timer > 0:
            big.render_to(surf, (cx, cy + 40), self.powerup_msg, self.powerup_msg_color,
                          shadow=shadow, align="center")

        lm = self.level_manager
        if lm.levelup_timer > 0 and (int(lm.levelup_timer * 6) % 2 == 0 or lm.levelup_timer < 1.5):
            big.render_to(surf, (cx, cy - 50), f"LEVEL {lm.level}!", C["ye3"],
                          shadow=shadow, align="center")

        if self.coop_ai:
            if self.ai_dead_msg_timer > 0:
                small.render_to(surf, (cx, 330), "AI DOWN!", C["rd3"], shadow=shadow, align="center")
        elif self.ai_error_msg_timer > 0:
            small.render_to(surf, (cx, 330), "NO COMPATIBLE AI GENOME - PLAYING SOLO",
                            C["rd3"], shadow=shadow, align="center")

        if self.paused:
            surf.blit(view.veil, (0, 0))
            big.render_to(surf, (cx, cy - 20), "PAUSED", C["cy3"], shadow=shadow, align="center")
            small.render_to(surf, (cx, cy + 4), "P / START  RESUME", C["n6"], shadow=shadow,
                            align="center")
            small.render_to(surf, (cx, cy + 16), "ESC  QUIT TO MENU", C["n6"], shadow=shadow,
                            align="center")

        if self.game_over:
            self._draw_game_over(surf)

    def _draw_game_over(self, surf):
        view = self.view
        big, small = view.big, view.small
        shadow = C["n0"]
        cx = surf.get_width() // 2
        surf.blit(view.veil, (0, 0))
        if self.game_over_phase == 1:
            big.render_to(surf, (cx, 96), "GAME OVER", C["rd3"], shadow=shadow, align="center")
            big.render_to(surf, (cx, 126), f"SCORE {self.score}", C["n7"], shadow=shadow,
                          align="center")
            small.render_to(surf, (cx, 160), "ENTER YOUR NAME", C["ye3"], shadow=shadow,
                            align="center")
            self.cursor_blink += 1
            cursor = "_" if (self.cursor_blink // 15) % 2 == 0 else " "
            big.render_to(surf, (cx, 178), self.player_name + cursor, C["n7"], shadow=shadow,
                          align="center")
            small.render_to(surf, (cx, 212), "ENTER  CONFIRM    ESC  MENU", C["n5"],
                            shadow=shadow, align="center")
        elif self.game_over_phase == 2:
            big.render_to(surf, (cx, 40), "TOP 10", C["ye3"], shadow=shadow, align="center")
            small.render_to(surf, (cx - 110, 64), "#   NAME", C["n5"], shadow=shadow)
            small.render_to(surf, (cx + 110, 64), "SCORE", C["n5"], shadow=shadow, align="right")
            for i, entry in enumerate(self.high_scores):
                color = C["ye3"] if i == self.player_rank else C["n7"]
                y = 80 + i * 18
                small.render_to(surf, (cx - 110, y), f"{i + 1:<3} {entry['name'].upper()}",
                                color, shadow=shadow)
                small.render_to(surf, (cx + 110, y), str(entry['score']), color,
                                shadow=shadow, align="right")
            if self.player_rank == -1:
                small.render_to(surf, (cx, 268), f"YOUR SCORE {self.score}", C["n6"],
                                shadow=shadow, align="center")
            small.render_to(surf, (cx, 300), "ENTER  PLAY AGAIN    ESC  MENU", C["ye3"],
                            shadow=shadow, align="center")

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

    def _restart(self, seed=None):
        """Ricomincia il gioco: nuova partita del World e stato della UI."""
        self.world.reset(seed)
        self.view.reset()
        self.powerup_msg_timer = 0.0
        self.game_over = False
        self.game_over_phase = 0
        self.paused = False
        self.hitstop = 0
        self.player_name = ""
        self.cursor_blink = 0
        self.ai_dead_msg_timer = 0.0
        self.input.clear_pulses()
        self._load_hi_score()
        self._start_recording()
        self.audio.start_music()
        self._start_clock()
