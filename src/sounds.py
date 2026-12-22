"""Audio del gioco: listener degli eventi del World su AudioManager.

Gli effetti e la musica sono file pre-generati in assets/audio
(tools/audio/) e li suona `src.audio.AudioManager`. Qui restano:
- `get_audio()`: l'AudioManager condiviso da menu e partita (creato alla
  prima richiesta, dopo `audio.pre_init()` e `pygame.init()` in main.py);
- `GameAudio`: traduce gli eventi di un passo (World.events) in effetti,
  con il pan sulla x dell'evento, e sceglie la musica della partita
  (Endless: il brano del bioma corrente, boss e stinger della campagna);
- `SoundManager`: shim dei vecchi metodi play_* per chi li usa ancora.

Tabella evento -> suono (la stessa di tools/audio/README.md; "giocatore" e'
la nave `human`, "alleata" ogni altra nave, l'AI in coop):

    shot_fired          giocatore: shoot_t{tier}; alleata: ally_shoot
    missile_fired       giocatore: missile; alleata: ally_missile
    enemy_shot          enemy_shoot (tenue, max 4 voci)
    enemy_hit           giocatore: enemy_hit, missile_hit se il colpo e' di
                        un missile; alleata: muto
    enemy_killed        bullet: explosion_s/m/l per taglia (elite m, Bulwark
                        l); missile: missile_hit + esplosione; bomba e
                        speronamento: niente (li coprono bomb e il colpo)
    telegraph_start     telegraph
    asteroid_hit        giocatore: enemy_hit; alleata: muto
    asteroid_destroyed  asteroid_break
    pickup_collected    giocatore: pickup_<ptype>; alleata: muto
    bomb_used           bomb
    level_up            level_up
    biome_change        Endless: crossfade al brano del bioma
    shield_hit/_break   giocatore: shield_hit / shield_break; alleata: muto
    ship_hit            giocatore con vite: player_hit; ingresso
                        nell'ultima vita: low_life_alarm (una volta, tace
                        da solo dopo 8 s); alleata: muto
    extra_life          giocatore: extra_life (ferma l'allarme)
    ship_eliminated     alleata: ally_down
    weapon_down         niente (cade con ship_hit: lo copre player_hit)
    hazard_start        niente per ora (avviso solo visivo, nessun effetto S3)
    game_over           stop dell'allarme, player_death, stinger game_over
    boss_warning        stinger boss_warning (abbassa la musica)
    boss_spawn          musica boss (boss_final per l'Eclipse)
    boss_hit            boss_hit
    boss_phase          boss_phase
    boss_death          boss_death
    stage_clear         stop della musica, stinger stage_clear
    campaign_victory    stop della musica, stinger victory
    (stato)             new_record la prima volta che lo score supera il
                        record della tabella nella partita

Se il manifest non ha un suono (manager finti dei test, asset vecchi) si
ripiega su quello generico: shoot, explosion, powerup.
"""

from src import audio

MUSIC_TRACK = "title"   # brano di ripiego (manager senza i brani di stage)

# Kind della campagna (M6): il boss finale ha il suo brano
FINAL_BOSSES = {"eclipse", "boss_eclipse"}

# Esplosione per archetipo (gli elite usano la media)
EXPLOSION_BY_KIND = {"bulwark": "explosion_l"}
EXPLOSION_SMALL = "explosion_s"
EXPLOSION_ELITE = "explosion_m"

# Ripieghi quando il manifest non ha l'evento
_FALLBACK = {
    "explosion_s": "explosion", "explosion_m": "explosion", "explosion_l": "explosion",
    "pickup_engine": "powerup", "pickup_weapon": "powerup", "pickup_shield": "powerup",
    "pickup_bomb": "powerup", "pickup_missile": "powerup",
    **{f"shoot_t{t}": "shoot" for t in range(1, 7)},
}

ALARM = "low_life_alarm"

_AUDIO = None


def get_audio():
    """AudioManager condiviso (backend nullo se il mixer non si apre)."""
    global _AUDIO
    if _AUDIO is None:
        _AUDIO = audio.AudioManager()
    return _AUDIO


def biome_track(biome):
    """Brano dell'Endless per un bioma: indice del director o nome."""
    if isinstance(biome, int):
        from src.gfx import biomes
        biome = biomes.NAMES[biome % len(biomes.NAMES)]
    return audio.music_for_biome(str(biome))


def start_biome_track():
    """Brano del primo bioma dell'Endless (la City: stage_c)."""
    return biome_track(0)


class GameAudio:
    """Effetti e musica della partita dagli eventi del World.

    `human` e' l'indice della nave che "si sente" (spari, colpi, pickup):
    la nave AI della coop ha spari e missili piu' bassi e i suoi colpi
    subiti restano muti. `music`: 'biome' (Endless, segue `biome_change`),
    un nome di brano (fisso) o None (la musica la sceglie la scena).
    `track` e' il brano che GameAudio ha avviato (None se non ne ha scelto
    uno o dopo `stop_music`, e allora `stopped` e' True): la scena di gioco
    lo usa come `Scene.music`, cosi' un cambio di pila (pausa, opzioni) non
    riporta la musica a quella di partenza.
    """

    def __init__(self, manager=None, human=0, music="biome"):
        self.am = manager if manager is not None else get_audio()
        self.human = human
        self.music_mode = music
        if hasattr(self.am, "events"):
            self._events = set(self.am.events())
        else:
            self._events = None
        names = {}
        for name, fb in _FALLBACK.items():
            names[name] = name if self._has(name) or not self._has(fb) else fb
        self._names = names
        self.shoot_events = {t: names[f"shoot_t{t}"] for t in range(1, 7)}
        self.hi_score = 0          # record della tabella (0: nessun new_record)
        self.reset()

    def _has(self, name):
        return self._events is None or name in self._events

    def _name(self, name):
        return self._names.get(name, name)

    def reset(self):
        """Nuova partita: allarme spento, record da battere, primo bioma."""
        self._lives = None
        self._record_played = False
        self.track = self._initial_track()
        self.stopped = False       # True dopo stop_music (game over, fine stage)
        self._stop(ALARM)

    def _initial_track(self):
        mode = self.music_mode
        if mode == "biome":
            track = start_biome_track()
            tracks = self.am.tracks() if hasattr(self.am, "tracks") else None
            if tracks is not None and track not in tracks:
                return MUSIC_TRACK
            return track
        return mode

    def _stop(self, event):
        stop = getattr(self.am, "stop", None)
        if stop is not None:
            stop(event)

    def _set_music(self, track, fade_ms=1200):
        if track and track != self.track:
            self.track = track
            self.stopped = False
            self.am.play_music(track, fade_ms)

    # ── stato della nave del giocatore ──

    def _set_lives(self, lives):
        """Vite della nave del giocatore: l'allarme suona all'ingresso
        nell'ultima vita e si ferma quando le vite tornano sopra 1."""
        prev = self._lives
        self._lives = lives
        if prev is None or lives == prev:
            return
        if lives == 1 and prev > 1:
            self.am.play(ALARM)
        elif lives != 1 and prev == 1:
            self._stop(ALARM)

    def _check_record(self, score):
        if (not self._record_played and self.hi_score > 0 and score > self.hi_score):
            self._record_played = True
            self.am.play("new_record")

    # ── eventi ──

    def on_events(self, events, lives=None, score=None):
        """Suoni degli eventi di un passo.

        `lives` e `score` (opzionali) sono lo stato di fine passo della
        nave del giocatore e della partita: l'ingresso nell'ultima vita
        accende l'allarme, il superamento del record suona new_record.
        """
        play = self.am.play
        human = self.human
        name = self._name
        for etype, x, y, ship, data in events:
            mine = ship == human
            if etype == 'shot_fired':
                if mine:
                    play(self.shoot_events.get(data['tier'], self.shoot_events[1]), x=x)
                elif ship is not None:
                    play("ally_shoot", x=x)
            elif etype == 'enemy_shot':
                play("enemy_shoot", x=x)
            elif etype == 'enemy_hit':
                if mine:
                    cause = data.get('cause') if data else None
                    play("missile_hit" if cause == 'missile' else "enemy_hit", x=x)
            elif etype == 'enemy_killed':
                cause = data['cause']
                if cause in ('bullet', 'missile'):
                    if cause == 'missile':
                        play("missile_hit", x=x)
                    if data.get('elite'):
                        expl = EXPLOSION_ELITE
                    else:
                        expl = EXPLOSION_BY_KIND.get(data.get('kind'), EXPLOSION_SMALL)
                    play(name(expl), x=x)
            elif etype == 'telegraph_start':
                play("telegraph", x=x)
            elif etype == 'missile_fired':
                play("missile" if mine else "ally_missile", x=x)
            elif etype == 'asteroid_hit':
                if mine:
                    play("enemy_hit", x=x)
            elif etype == 'asteroid_destroyed':
                play("asteroid_break", x=x)
            elif etype == 'bomb_used':
                play("bomb")
            elif etype == 'pickup_collected':
                if mine:
                    play(name("pickup_" + str(data['ptype'])), x=x)
            elif etype == 'level_up':
                play("level_up")
            elif etype == 'biome_change':
                if self.music_mode == "biome":
                    self._set_music(biome_track(data['biome']))
            elif etype == 'shield_break':
                if mine:
                    play("shield_break")
            elif etype == 'shield_hit':
                if mine:
                    play("shield_hit", x=x)
            elif etype == 'ship_hit':
                if mine:
                    if data['lives'] > 0:
                        play("player_hit")
                    self._set_lives(data['lives'])
            elif etype == 'extra_life':
                if mine:
                    play("extra_life")
                    self._set_lives(data['lives'])
            elif etype == 'ship_eliminated':
                if not mine:
                    play("ally_down")
            elif etype == 'game_over':
                self._stop(ALARM)
                self._lives = 0
                play("player_death")
                play("game_over")
            # ── campagna (contratto di M6) ──
            elif etype == 'boss_warning':
                play("boss_warning")
            elif etype == 'boss_spawn':
                boss = str((data or {}).get('boss', '')).lower()
                self._set_music("boss_final" if boss in FINAL_BOSSES else "boss")
            elif etype == 'boss_hit':
                play("boss_hit", x=x)
            elif etype == 'boss_phase':
                play("boss_phase")
            elif etype == 'boss_death':
                play("boss_death")
            elif etype == 'stage_clear':
                self.stop_music(600)
                play("stage_clear")
            elif etype == 'campaign_victory':
                self.stop_music(800)
                play("victory")
        if lives is not None and self._lives != 0:
            self._set_lives(lives)
        if score is not None:
            self._check_record(score)

    # ── musica e controllo, delegati al manager ──

    def start_music(self):
        """Brano della partita (dal primo bioma, o quello fisso)."""
        self.reset()
        if self.track:
            self.am.play_music(self.track)

    def stop_music(self, fade_ms=800):
        """Musica in dissolvenza; anche l'allarme dell'ultima vita tace."""
        self._stop(ALARM)
        self.track = None
        self.stopped = True
        self.am.stop_music(fade_ms)

    def pause(self, sound=True):
        """Pausa: effetti sospesi, musica attenuata (non fermata), pause_in."""
        try:
            self.am.pause(music_db=audio.PAUSE_MUSIC_DB)
        except TypeError:          # manager senza attenuazione (finti dei test)
            self.am.pause()
        if sound:
            self.am.play("pause_in")

    def resume(self, sound=True):
        if sound:
            self.am.play("pause_out")
        self.am.resume()

    def update(self):
        self.am.update()


class SoundManager:
    """Shim dei vecchi metodi play_* sull'AudioManager condiviso."""

    def __init__(self, manager=None):
        self.am = manager if manager is not None else get_audio()

    def play_shoot(self):
        self.am.play("shoot")

    def play_explosion(self):
        self.am.play("explosion")

    def play_powerup(self):
        self.am.play("powerup")

    def play_player_hit(self):
        self.am.play("player_hit")

    def play_game_over(self):
        self.am.play("game_over")

    def play_missile(self):
        self.am.play("missile")

    def play_bomb(self):
        self.am.play("bomb")

    def play_level_up(self):
        self.am.play("level_up")

    def play_shield_hit(self):
        self.am.play("shield_hit")

    def play_shield_break(self):
        self.am.play("shield_break")

    def start_music(self):
        self.am.play_music(MUSIC_TRACK)

    def stop_music(self):
        self.am.stop_music()

    def pause_music(self):
        self.am.pause()

    def resume_music(self):
        self.am.resume()
