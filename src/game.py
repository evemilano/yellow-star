"""Partita giocabile (single player e coop umano + AI) sul nucleo World.

Le regole stanno tutte in `src.sim.world.World`: Game legge i tasti, chiede
le azioni della nave AI al controller, avanza il mondo a passo fisso con
World.step e reagisce alle differenze di stato con audio, messaggi e HUD.
"""

import math
import pygame
from settings import (
    SCREEN_WIDTH, SCREEN_HEIGHT, FPS, TITLE,
    WHITE, YELLOW, RED,
)
from src.parallax import ParallaxBackground
from src.scores import load_scores, save_score
from src.sounds import SoundManager
from src.ai.controller import NetworkController, decode_actions, keyboard_actions
from src.sim.obs import OBS_VERSION
from src.sim.world import World, MS_PER_FRAME

# Passo fisso: Game.run esegue _update(1.0) ogni MS_PER_FRAME ms di tempo reale
# (lo stesso passo virtuale di GameEnv), al massimo MAX_SIM_STEPS volte per frame
MAX_SIM_STEPS = 5

# Indici delle navi nel World
HUMAN_SHIP = 0
AI_SHIP = 1


class Game:
    def __init__(self, screen=None, record_for_ai=False, coop_ai=False, sound=None):
        """Partita su un World a 1 nave (umano) o 2 (umano + AI in coop).

        `sound`: gestore audio da usare al posto di un nuovo SoundManager
        (test headless: un oggetto con gli stessi metodi play_*).
        """
        if screen is None:
            pygame.init()
            self.screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
            pygame.display.set_caption(TITLE)
        else:
            self.screen = screen
        self.clock = pygame.time.Clock()
        self._sim_acc_ms = 0.0  # tempo reale non ancora simulato (ms)
        self.running = True
        self.game_over = False
        self.game_over_phase = 0  # 0=gioco, 1=inserimento nome, 2=classifica
        self.player_name = ""
        self.high_scores: list[dict] = []
        self.player_rank = -1
        self.cursor_blink = 0

        # Parallasse
        self.background = ParallaxBackground()

        self.font = pygame.font.Font(None, 36)
        self.font_big = pygame.font.Font(None, 72)

        # Notifica raccolta power-up (testo, colore, timer)
        self.powerup_msg = ""
        self.powerup_msg_color = WHITE
        self.powerup_msg_timer = 0.0

        # Audio
        self.sound = sound if sound is not None else SoundManager()

        # Icone HUD
        self.life_icon = self._create_life_icon()
        self.missile_icon = self._create_missile_icon()
        self.bomb_icon = self._create_bomb_icon()

        # Alone del campo protettivo bomba (lv10), pre-renderizzato: viene
        # blittato centrato sul giocatore invece di allocare ogni frame una
        # superficie a tutto schermo
        self._bomb_field_surf = pygame.Surface((164, 164), pygame.SRCALPHA)
        pygame.draw.circle(self._bomb_field_surf, (200, 80, 255, 30), (82, 82), 80)

        # Registrazione sessione per AI
        self.recorder = None
        self._frame_missile_pressed = False  # keydown missile, applicato in _update
        self._frame_bomb_pressed = False     # keydown bomba, applicato in _update
        self._pending_obs = None  # obs di fine passo precedente (recorder)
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
        self._make_world(2 if coop_ai else 1)
        if coop_ai and not self._load_ai_genome():
            # Genoma illeggibile o incompatibile: si gioca senza nave AI
            # (come dopo "AI eliminata!"), con un avviso a schermo
            self.coop_ai = False
            self._make_world(1)
            self.ai_error_msg_timer = 5.0

        # Osservazione iniziale per il recorder (accoppiata al primo passo)
        self._capture_pending_obs()

    def _make_world(self, n_ships):
        """Crea il World (nave 0 da tastiera, nave 1 da rete) e gli alias.

        Gli alias (player, gruppi, level_manager) sono gli stessi oggetti del
        World: HUD, disegno e HumanRecorder li leggono come prima.
        """
        # Missile e bomba dell'umano arrivano come keydown (pulse_inputs)
        self.world = World(n_ships=n_ships, pulse_inputs=(True, False)[:n_ships])
        self.world.reset()
        human = self.world.ships[HUMAN_SHIP]
        self.player = human.player
        self.bullets = human.bullets
        self.missiles = human.missiles
        self.enemies = self.world.enemies
        self.asteroids = self.world.asteroids
        self.powerups = self.world.powerups
        self.explosions = self.world.explosions
        self.enemy_bullets = self.world.enemy_bullets
        self.level_manager = self.world.level_manager
        if n_ships > AI_SHIP:
            ai = self.world.ships[AI_SHIP]
            self.ai_ship = ai
            self.ai_player = ai.player
            self.ai_bullets = ai.bullets
            self.ai_missiles = ai.missiles
        else:
            self.ai_ship = None
            self.ai_player = None
            self.ai_bullets = pygame.sprite.Group()
            self.ai_missiles = pygame.sprite.Group()

    @property
    def score(self):
        """Punteggio condiviso della partita (World.score)."""
        return self.world.score

    def _create_life_icon(self) -> pygame.Surface:
        """Piccola icona jet per l'HUD delle vite."""
        surf = pygame.Surface((24, 10), pygame.SRCALPHA)
        c = (120, 130, 150)
        pygame.draw.rect(surf, c, (2, 3, 18, 4))
        pygame.draw.polygon(surf, c, [(20, 5), (24, 5), (20, 3)])
        pygame.draw.polygon(surf, (85, 95, 115), [(8, 3), (12, 0), (14, 3)])
        pygame.draw.polygon(surf, (85, 95, 115), [(8, 7), (12, 10), (14, 7)])
        pygame.draw.line(surf, (85, 95, 115), (3, 2), (5, 3), 1)
        pygame.draw.line(surf, (85, 95, 115), (3, 8), (5, 7), 1)
        return surf

    def _create_missile_icon(self) -> pygame.Surface:
        """Piccola icona missile per l'HUD."""
        surf = pygame.Surface((20, 8), pygame.SRCALPHA)
        # Corpo
        pygame.draw.rect(surf, (200, 60, 40), (4, 2, 12, 4))
        # Ogiva
        pygame.draw.polygon(surf, (220, 220, 220), [(16, 2), (20, 4), (16, 6)])
        # Alette
        pygame.draw.line(surf, (160, 45, 30), (4, 0), (4, 2), 2)
        pygame.draw.line(surf, (160, 45, 30), (4, 6), (4, 8), 2)
        # Fiamma
        pygame.draw.rect(surf, (255, 180, 50), (0, 3, 4, 2))
        return surf

    def _create_bomb_icon(self) -> pygame.Surface:
        """Piccola icona bomba per l'HUD."""
        surf = pygame.Surface((16, 16), pygame.SRCALPHA)
        # Corpo bomba
        pygame.draw.circle(surf, (200, 80, 255), (8, 9), 6)
        pygame.draw.circle(surf, (160, 50, 220), (8, 9), 6, 1)
        # Miccia
        pygame.draw.line(surf, (180, 180, 180), (8, 3), (10, 1), 2)
        # Scintilla
        pygame.draw.circle(surf, (255, 255, 100), (10, 1), 2)
        return surf

    def run(self):
        self.sound.start_music()
        self._start_clock()
        try:
            while self.running:
                steps = self._sim_steps(self.clock.tick(FPS))
                self._handle_events()
                # Passo fisso come GameEnv: dt = 1.0 per ogni passo
                for _ in range(steps):
                    if self.game_over:
                        break
                    self._update(1.0)
                self._draw()
        finally:
            # Uscita verso il menu (ESC o chiusura): la BGM non deve restare
            # in loop sul suo canale nel menu o durante il training
            self.sound.stop_music()

    def _start_clock(self):
        """Azzera Clock e accumulatore all'avvio di run().

        Il Clock nasce in __init__, prima della generazione dell'audio (alcuni
        secondi): senza questo reset il primo frame recupererebbe quel tempo
        con MAX_SIM_STEPS passi. I timer di gioco sono in passi del World
        (tempo virtuale) e partono da zero con la partita.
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

    def _handle_events(self):
        # Missile e bomba qui impostano solo i flag keydown: li applica (e il
        # recorder li registra) il primo _update successivo, poi si azzerano.
        # Con il passo fisso un frame può eseguire 0, 1 o più passi, e il
        # keydown vale per il primo. Anche lo sparo si applica in _update
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    self.running = False

                # ── Fase 1: inserimento nome ──
                elif self.game_over_phase == 1:
                    if event.key == pygame.K_RETURN and self.player_name:
                        self.player_rank = save_score(
                            self.player_name, self.score
                        )
                        self.high_scores = load_scores()
                        self.game_over_phase = 2
                    elif event.key == pygame.K_BACKSPACE:
                        self.player_name = self.player_name[:-1]
                    else:
                        ch = event.unicode
                        if ch and ch.isprintable() and len(self.player_name) < 10:
                            self.player_name += ch

                # ── Fase 2: classifica → restart ──
                elif self.game_over_phase == 2:
                    if event.key == pygame.K_RETURN:
                        self._restart()

                # ── Gioco attivo ──
                elif not self.game_over:
                    if event.key == pygame.K_m:
                        self._frame_missile_pressed = True
                    elif event.key == pygame.K_b:
                        self._frame_bomb_pressed = True

    def _update(self, dt: float):
        # Registra frame per AI: osservazione di fine passo precedente
        # (_pending_obs) e azioni di questo passo, come la coppia di GameEnv
        if self.recorder is not None:
            self.recorder.record_frame(self)
        # Keydown missile/bomba consumati: valgono solo per questo passo
        missile_pressed = self._frame_missile_pressed
        bomb_pressed = self._frame_bomb_pressed
        self._frame_missile_pressed = False
        self._frame_bomb_pressed = False

        # Azioni del passo: umano dai tasti (stessa azione che registra il
        # recorder), nave AI dalla rete sullo stato di fine passo precedente
        actions = [keyboard_actions(pygame.key.get_pressed(), missile_pressed, bomb_pressed)]
        if self.coop_ai:
            actions.append(self._ai_actions())

        world = self.world
        human = world.ships[HUMAN_SHIP]
        prev = self._snapshot_stats()

        self.background.update(dt, self.level_manager.level)

        # Timer visivi (prima del passo: un colpo di questo passo riparte da 0.6)
        if self.powerup_msg_timer > 0:
            self.powerup_msg_timer -= dt / FPS
        if self.player.shield_break_timer > 0:
            self.player.shield_break_timer -= dt / FPS

        done = world.step(actions, dt)

        self._react_to_step(prev, human)

        if done:
            self._trigger_game_over()
            return

        # Timer dei messaggi della nave AI
        if self.coop_ai:
            if self.ai_dead_msg_timer > 0:
                self.ai_dead_msg_timer -= dt / FPS
        elif self.ai_error_msg_timer > 0:
            # Timer avviso genoma AI non valido
            self.ai_error_msg_timer -= dt / FPS

        # Osservazione di fine passo: il recorder la accoppia alle azioni del
        # passo successivo
        self._capture_pending_obs()

    def _snapshot_stats(self):
        """Contatori del World letti prima del passo (per audio e messaggi)."""
        ships = self.world.ships
        h = ships[HUMAN_SHIP]
        return {
            'level': self.level_manager.level,
            'kills': sum(s.enemies_killed + s.missile_kills for s in ships),
            'bombs': sum(s.bombs_used for s in ships),
            'shots': h.shots_fired,
            'missiles_fired': h.missiles_fired,
            'shield_hits': h.shield_hits,
            'shield_breaks': h.shield_breaks,
            'lives': h.player.lives,
            'ai_eliminated': self.ai_ship.eliminated if self.ai_ship else True,
        }

    def _react_to_step(self, prev, human):
        """Audio e messaggi dalle differenze di stato del passo appena giocato."""
        ships = self.world.ships
        sound = self.sound
        if human.shots_fired > prev['shots']:
            sound.play_shoot()
        if human.missiles_fired > prev['missiles_fired']:
            sound.play_missile()
        for _ in range(sum(s.bombs_used for s in ships) - prev['bombs']):
            sound.play_bomb()
        # Un'esplosione sonora per nemico abbattuto da proiettile o missile
        # (la bomba ha il suo suono)
        for _ in range(sum(s.enemies_killed + s.missile_kills for s in ships) - prev['kills']):
            sound.play_explosion()
        for ship in ships:
            for ptype in ship.step_pickups:
                sound.play_powerup()
                if ship is human and ptype != 'missile':
                    self._show_powerup_msg(ptype)
        if self.level_manager.level > prev['level']:
            sound.play_level_up()
        # Colpo all'umano (alla perdita dell'ultima vita suona il game over)
        if not self.world.done:
            if human.shield_breaks > prev['shield_breaks']:
                sound.play_shield_break()
            elif human.shield_hits > prev['shield_hits']:
                sound.play_shield_hit()
            elif human.player.lives < prev['lives']:
                sound.play_player_hit()
        # Nave AI eliminata in questo passo
        if self.ai_ship is not None and self.ai_ship.eliminated and not prev['ai_eliminated']:
            self.ai_dead_msg_timer = 3.0

    def _capture_pending_obs(self):
        """Salva l'osservazione corrente per il recorder (solo se attivo).

        Chiamata a fine _update, in __init__ e in _restart: la coppia
        registrata e' (stato prima delle azioni, azioni), come in GameEnv.
        """
        if self.recorder is not None:
            self._pending_obs = self.recorder.observe(self)

    def _draw(self):
        self.background.draw(self.screen)

        # Proiettili e missili
        self.bullets.draw(self.screen)
        self.missiles.draw(self.screen)
        # Proiettili AI
        if self.coop_ai:
            self.ai_bullets.draw(self.screen)
            self.ai_missiles.draw(self.screen)
        # Proiettili nemici
        self.enemy_bullets.draw(self.screen)
        # Power-ups
        self.powerups.draw(self.screen)
        # Nemici
        self.enemies.draw(self.screen)
        # Asteroidi
        self.asteroids.draw(self.screen)
        # Esplosioni (sopra tutto tranne HUD)
        self.explosions.draw(self.screen)

        # Nave AI (con tinta azzurra)
        if self.coop_ai and self.ai_player and self.ai_player.visible and self.ai_player.lives > 0:
            tinted = self._tint_surface(self.ai_player.image, (0, 150, 255))
            self.screen.blit(tinted, self.ai_player.rect)
            # Label "AI" sopra la nave
            ai_label = self.font.render("AI", True, (0, 200, 255))
            self.screen.blit(ai_label, ai_label.get_rect(
                midbottom=(self.ai_player.rect.centerx, self.ai_player.rect.top - 2)
            ))

        # Giocatore
        if self.player.visible:
            self.screen.blit(self.player.image, self.player.rect)

        # Bolla scudo attorno al giocatore
        if self.player.shield_hp > 0 and self.player.visible:
            cx, cy = self.player.rect.center
            radius = max(self.player.rect.width, self.player.rect.height) // 2 + 8
            shield_surf = pygame.Surface((radius * 2 + 4, radius * 2 + 4), pygame.SRCALPHA)
            sc = shield_surf.get_rect().center
            # Intensità basata sugli HP (più HP = più opaco)
            intensity = self.player.shield_hp / max(self.player.upgrades.shield_max, 1)
            base_alpha = int(25 + 35 * intensity)
            # Pulsazione leggera
            pulse = 0.85 + 0.15 * math.sin(pygame.time.get_ticks() * 0.005)
            # Alone esterno
            pygame.draw.circle(shield_surf, (80, 150, 255, int(base_alpha * 0.5 * pulse)),
                               sc, radius)
            # Bordo luminoso
            border_alpha = int((60 + 40 * intensity) * pulse)
            pygame.draw.circle(shield_surf, (120, 200, 255, border_alpha),
                               sc, radius, 2)
            self.screen.blit(shield_surf, (cx - sc[0], cy - sc[1]))

        # Effetto rottura scudo (frammenti che si espandono)
        if self.player.shield_break_timer > 0:
            cx, cy = self.player.rect.center
            progress = 1.0 - self.player.shield_break_timer / 0.6
            alpha = int(255 * (1.0 - progress))
            break_surf = pygame.Surface((200, 200), pygame.SRCALPHA)
            bc = break_surf.get_rect().center
            # Anello che si espande
            ring_r = int(30 + 50 * progress)
            ring_alpha = max(0, alpha)
            pygame.draw.circle(break_surf, (120, 200, 255, ring_alpha),
                               bc, ring_r, 3)
            # Frammenti (archi che si allontanano)
            num_frags = 8
            for j in range(num_frags):
                angle = j * (2 * math.pi / num_frags) + progress * 0.5
                frag_r = int(25 + 60 * progress)
                fx = bc[0] + int(math.cos(angle) * frag_r)
                fy = bc[1] + int(math.sin(angle) * frag_r)
                frag_alpha = max(0, int(alpha * 0.8))
                frag_len = max(2, int(8 * (1.0 - progress)))
                ex = fx + int(math.cos(angle) * frag_len)
                ey = fy + int(math.sin(angle) * frag_len)
                pygame.draw.line(break_surf, (150, 220, 255, frag_alpha),
                                 (fx, fy), (ex, ey), 2)
            self.screen.blit(break_surf, (cx - bc[0], cy - bc[1]))

        # ── HUD ──
        # Vite (alto a sinistra)
        for i in range(self.player.lives):
            self.screen.blit(self.life_icon, (10 + i * 28, 10))

        # Scudo (barretta sotto le vite)
        up = self.player.upgrades
        if up.shield_max > 0:
            bar_x, bar_y = 10, 24
            bar_w = up.shield_max * 14
            # Sfondo barra
            pygame.draw.rect(self.screen, (40, 40, 80), (bar_x, bar_y, bar_w, 6))
            # Riempimento
            fill_w = self.player.shield_hp * 14
            if fill_w > 0:
                pygame.draw.rect(self.screen, (80, 150, 255), (bar_x, bar_y, fill_w, 6))
            pygame.draw.rect(self.screen, (120, 180, 255), (bar_x, bar_y, bar_w, 6), 1)

        # Missili (sotto le vite/scudo)
        hud_y = 34 if up.shield_max > 0 else 30
        if self.player.missiles > 0:
            for i in range(self.player.missiles):
                self.screen.blit(self.missile_icon, (10 + i * 24, hud_y))
            # Label tasto
            m_text = self.font.render("[M]", True, (255, 180, 50))
            self.screen.blit(m_text, (10 + self.player.missiles * 24 + 4, hud_y - 2))

        # Bombe (sotto i missili)
        if self.player.bombs > 0:
            bomb_y = hud_y + (14 if self.player.missiles > 0 else 0)
            for i in range(self.player.bombs):
                self.screen.blit(self.bomb_icon, (10 + i * 20, bomb_y))
            b_text = self.font.render("[B]", True, (200, 80, 255))
            self.screen.blit(b_text, (10 + self.player.bombs * 20 + 4, bomb_y))

        # Livello (alto al centro)
        level_text = self.font.render(
            f"Level {self.level_manager.level}", True, YELLOW
        )
        self.screen.blit(
            level_text, level_text.get_rect(midtop=(SCREEN_WIDTH // 2, 10))
        )

        # Score (alto a destra)
        score_text = self.font.render(f"{self.score}", True, WHITE)
        score_rect = score_text.get_rect(topright=(SCREEN_WIDTH - 15, 10))
        self.screen.blit(score_text, score_rect)

        # Livelli potenziamenti (alto a destra, sotto lo score)
        upgrade_y = 32
        upgrade_info = [
            ("M", up.levels["engine"], (80, 220, 80)),
            ("W", up.levels["weapon"], (255, 150, 50)),
            ("S", up.levels["shield"], (80, 150, 255)),
            ("B", up.levels["bomb"], (200, 80, 255)),
        ]
        for label, lv, color in upgrade_info:
            if lv > 0:
                txt = self.font.render(f"{label}{lv}", True, color)
                txt_rect = txt.get_rect(topright=(SCREEN_WIDTH - 15, upgrade_y))
                self.screen.blit(txt, txt_rect)
                upgrade_y += 22

        # Notifica raccolta power-up
        if self.powerup_msg_timer > 0:
            alpha = min(255, int(self.powerup_msg_timer * 200))
            msg_surf = self.font.render(self.powerup_msg, True, self.powerup_msg_color)
            msg_surf.set_alpha(alpha)
            self.screen.blit(
                msg_surf, msg_surf.get_rect(center=(SCREEN_WIDTH // 2,
                                                     SCREEN_HEIGHT // 2 + 30))
            )

        # Campo protettivo bomba (alone viola) attorno alla nave che l'ha lanciata
        # (bomb_field_until e' in passi del World)
        frame = self.world.frame_count
        if frame < self.world.ships[HUMAN_SHIP].bomb_field_until:
            self.screen.blit(
                self._bomb_field_surf,
                self._bomb_field_surf.get_rect(center=self.player.rect.center)
            )
        if (self.coop_ai and not self.ai_ship.eliminated
                and frame < self.ai_ship.bomb_field_until):
            self.screen.blit(
                self._bomb_field_surf,
                self._bomb_field_surf.get_rect(center=self.ai_player.rect.center)
            )

        # Notifica LEVEL UP
        if self.level_manager.levelup_timer > 0:
            alpha = min(255, int(self.level_manager.levelup_timer * 200))
            lu_surf = self.font_big.render(
                f"LEVEL {self.level_manager.level}!", True, YELLOW
            )
            lu_surf.set_alpha(alpha)
            self.screen.blit(
                lu_surf, lu_surf.get_rect(center=(SCREEN_WIDTH // 2,
                                                   SCREEN_HEIGHT // 2 - 40))
            )

        # HUD AI coop
        if self.coop_ai:
            if self.ai_player and self.ai_player.lives > 0:
                # Vite AI (in basso a sinistra)
                ai_hud = self.font.render("AI:", True, (0, 200, 255))
                self.screen.blit(ai_hud, (10, SCREEN_HEIGHT - 36))
                for i in range(self.ai_player.lives):
                    tinted_icon = self._tint_surface(self.life_icon, (0, 150, 255))
                    self.screen.blit(tinted_icon, (50 + i * 28, SCREEN_HEIGHT - 32))
            elif self.ai_dead_msg_timer > 0:
                alpha = min(255, int(self.ai_dead_msg_timer * 150))
                msg = self.font.render("AI eliminata!", True, (255, 100, 100))
                msg.set_alpha(alpha)
                self.screen.blit(msg, msg.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT - 40)))
        elif self.ai_error_msg_timer > 0:
            # Coop avviata ma genoma AI non caricabile
            alpha = min(255, int(self.ai_error_msg_timer * 150))
            msg = self.font.render("Genoma AI non valido: si gioca senza AI",
                                   True, (255, 100, 100))
            msg.set_alpha(alpha)
            self.screen.blit(msg, msg.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT - 40)))

        # Game Over
        if self.game_over:
            overlay = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
            overlay.fill((0, 0, 0, 160))
            self.screen.blit(overlay, (0, 0))

            cx = SCREEN_WIDTH // 2

            if self.game_over_phase == 1:
                # ── Fase 1: inserimento nome ──
                go_text = self.font_big.render("GAME OVER", True, RED)
                self.screen.blit(go_text, go_text.get_rect(center=(cx, 200)))

                final_score = self.font.render(f"Score: {self.score}", True, WHITE)
                self.screen.blit(final_score, final_score.get_rect(center=(cx, 270)))

                prompt = self.font.render("Inserisci il tuo nome:", True, YELLOW)
                self.screen.blit(prompt, prompt.get_rect(center=(cx, 340)))

                # Campo nome con cursore lampeggiante
                self.cursor_blink += 1
                cursor = "|" if (self.cursor_blink // 15) % 2 == 0 else ""
                name_display = self.player_name + cursor
                name_text = self.font_big.render(name_display, True, WHITE)
                self.screen.blit(name_text, name_text.get_rect(center=(cx, 400)))

                hint = self.font.render("Premi INVIO per confermare", True, (150, 150, 150))
                self.screen.blit(hint, hint.get_rect(center=(cx, 470)))

            elif self.game_over_phase == 2:
                # ── Fase 2: classifica Top 10 ──
                title = self.font_big.render("TOP 10", True, YELLOW)
                self.screen.blit(title, title.get_rect(center=(cx, 100)))

                # Intestazione colonne
                header = self.font.render(
                    f"{'#':<4}{'NOME':<14}{'SCORE':>8}", True, (180, 180, 180)
                )
                self.screen.blit(header, header.get_rect(center=(cx, 160)))

                # Righe classifica
                for i, entry in enumerate(self.high_scores):
                    color = YELLOW if i == self.player_rank else WHITE
                    row_text = self.font.render(
                        f"{i + 1:<4}{entry['name']:<14}{entry['score']:>8}",
                        True, color,
                    )
                    y = 200 + i * 36
                    self.screen.blit(row_text, row_text.get_rect(center=(cx, y)))

                # Punteggio giocatore (se fuori top 10)
                if self.player_rank == -1:
                    your = self.font.render(
                        f"Il tuo score: {self.score}", True, (150, 150, 150)
                    )
                    self.screen.blit(your, your.get_rect(center=(cx, 580)))

                restart_text = self.font.render(
                    "Premi INVIO per ricominciare", True, YELLOW
                )
                self.screen.blit(
                    restart_text, restart_text.get_rect(center=(cx, 630))
                )

        pygame.display.flip()

    def _trigger_game_over(self):
        """Attiva il game over con suono e pausa musica (una volta per partita)."""
        if self.game_over:
            return
        self.game_over = True
        self.game_over_phase = 1
        self.sound.play_game_over()
        self.sound.pause_music()

        # Salva sessione registrata per AI
        if self.recorder is not None:
            self.recorder.save_session(self.score)
            from src.human_recorder import HumanRecorder
            self.recorder = HumanRecorder()  # reset per la prossima partita

    _POWERUP_COLORS = {
        "engine": (80, 220, 80),
        "weapon": (255, 150, 50),
        "shield": (80, 150, 255),
        "bomb": (200, 80, 255),
    }
    _POWERUP_NAMES = {
        "engine": "MOTORE",
        "weapon": "ARMA",
        "shield": "SCUDO",
        "bomb": "BOMBA",
    }

    def _show_powerup_msg(self, ptype: str):
        """Mostra notifica di raccolta power-up."""
        lv = self.player.upgrades.levels[ptype]
        name = self._POWERUP_NAMES.get(ptype, ptype.upper())
        self.powerup_msg = f"+{name} LV.{lv}"
        self.powerup_msg_color = self._POWERUP_COLORS.get(ptype, WHITE)
        self.powerup_msg_timer = 2.0

    # ── AI Coop ──

    def _load_ai_genome(self) -> bool:
        """Carica il miglior genoma NEAT per la nave AI.

        Ritorna False (e stampa l'errore in console) se ai/best_genome.pkl
        manca, è corrotto o non è compatibile con la config: il menu controlla
        solo che il file esista, e la coop non deve crashare.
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

    @staticmethod
    def _tint_surface(surface, tint_color):
        """Ritorna una copia della surface con una tinta di colore applicata."""
        tinted = surface.copy()
        overlay = pygame.Surface(tinted.get_size(), pygame.SRCALPHA)
        overlay.fill((*tint_color, 80))
        tinted.blit(overlay, (0, 0), special_flags=pygame.BLEND_RGBA_ADD)
        return tinted

    def _restart(self):
        """Ricomincia il gioco: nuova partita del World e stato della UI."""
        self.world.reset()
        self.powerup_msg_timer = 0.0
        self.game_over = False
        self.game_over_phase = 0
        self.player_name = ""
        self.cursor_blink = 0
        self._frame_missile_pressed = False
        self._frame_bomb_pressed = False
        self.ai_dead_msg_timer = 0.0
        self.sound.resume_music()

        # Osservazione iniziale della nuova partita per il recorder
        self._capture_pending_obs()
