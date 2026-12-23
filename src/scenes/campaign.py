"""Scene della campagna (M6): selezione, intro, partita, fine stage, continue,
vittoria.

Grafo:

    Main Menu -> CampaignSelect -> StageIntro -> CampaignGame
    CampaignGame --stage finito--> StageClear -> StageIntro (stage dopo)
                                              -> Victory (dopo il 7) -> Results
    CampaignGame --game over--> Continue (se restano continue)
                                  CONTINUE -> CampaignGame dall'ultimo checkpoint
                                  GIVE UP / tempo scaduto -> Results
    Results -> Name Entry (top 10) -> Leaderboard (PLAY AGAIN = CampaignSelect)

`CampaignRun` e' lo stato di una run (non salvato): difficolta', stage
corrente, continue rimasti (CONTINUES), loadout di inizio stage e i totali
per i risultati. `save.json` (src/save.py) tiene gli stage sbloccati, i
record per stage e la difficolta' scelta. La classifica e' la tabella
`campaign:<difficolta'>:solo`.

Musica (`Scene.music`, brani di assets/audio): la scena di gioco suona il
brano dello stage e passa a `boss` / `boss_final` quando il boss entra
(Game.music); fine stage e continue sono in silenzio (spazio agli stinger
di S4, che suonano sugli eventi), la vittoria riprende il tema `title`.
"""

import pygame

from src import input as inp
from src import strings as S
from src.app import Scene
from src.content.bosses import BOSSES
from src.content.stages import STAGES, STAGE_COUNT, get_stage
from src.save import CampaignSave
from src.scenes.common import MenuScene, confirm_glyph, back_glyph
from src.scenes.gameplay import GameScene, GAME_OVER_HOLD_STEPS
from src.sim.stage_director import Loadout
from src.ui import layout as L
from src.ui import text as T
from src.ui import theme
from src.ui.widgets import Button, Choice, Form, Label, Menu

CONTINUES = 3
CONTINUE_SECONDS = 10
INTRO_MS = 2800
CLEAR_HOLD_STEPS = 150          # passi di effetti dopo stage_clear
DIFFICULTIES = ("easy", "normal", "hard")


def _fmt_time(seconds):
    s = int(seconds)
    return f"{s // 60}:{s % 60:02d}"


class CampaignRun:
    """Una run della campagna (vedi docstring del modulo)."""

    def __init__(self, difficulty="normal", start_stage=1, seed=None):
        self.difficulty = difficulty
        self.start_stage = start_stage
        self.stage = start_stage
        self.seed = seed
        self.continues = CONTINUES
        self.continues_used = 0
        self.loadout = Loadout.for_stage(start_stage)
        self.seconds = 0.0
        self.kills = 0
        self.shots = 0
        self.hits = 0
        self.lives_lost = 0
        self.last_clear = None

    @property
    def table(self):
        return f"campaign:{self.difficulty}:solo"

    def add_stats(self, game):
        """Somma le statistiche della partita (stage finito o run finita)."""
        ship = game.world.ships[0]
        self.seconds += game.world.tick / 60.0
        self.kills += ship.total_kills
        self.shots += ship.shots_fired
        self.hits += ship.shots_hit
        self.lives_lost += ship.lives_lost

    def advance(self, game):
        """Stage finito: statistiche, loadout per lo stage dopo."""
        self.add_stats(game)
        self.loadout = Loadout.from_world(game.world).copy(missed=False)
        self.stage += 1

    def summary(self, score, hi_score=0, cleared=False):
        """Riepilogo per la ResultsScene (stessi campi dell'Endless)."""
        stage = min(self.stage, STAGE_COUNT)
        return {
            "score": score,
            "level": stage,
            "stage": stage,
            "stage_name": get_stage(stage).name,
            "seconds": self.seconds,
            "kills": self.kills,
            "accuracy": (self.hits / self.shots) if self.shots else None,
            "lives_lost": self.lives_lost,
            "coop": False,
            "mode": "campaign",
            "difficulty": self.difficulty,
            "table": self.table,
            "hi_score": hi_score,
            "cleared": cleared,
            "continues_used": self.continues_used,
        }


def load_save():
    return CampaignSave.load()


# ── selezione ──────────────────────────────────────────────

class StageButton(Button):
    """Voce di uno stage: numero, nome e record (o lucchetto col motivo)."""

    def __init__(self, stage, best, enabled, reason):
        super().__init__(S.CAMPAIGN_STAGE.format(n=stage.number), f"stage_{stage.number}",
                         enabled=enabled, reason=reason,
                         desc=S.CAMPAIGN_STAGE_DESC.format(tagline=stage.tagline,
                                                           boss=BOSSES[stage.boss].name))
        self.stage = stage
        self.best = best

    def draw(self, surface, rect, focused):
        col = self.label_color(focused)
        if focused:
            theme.fill_alpha(surface, rect, theme.FOCUS_DARK, 120)
            surface.fill(theme.FOCUS, (rect.x, rect.y, 2, rect.height))
        T.draw(surface, (rect.x + L.g(1), rect.y + 4), self.label, col)
        T.draw(surface, (rect.x + L.g(9), rect.y + 4), self.stage.name,
               theme.TEXT if self.enabled else theme.FAINT)
        if not self.enabled:
            T.draw(surface, (rect.right - L.g(1), rect.y + 4), self.reason, theme.FAINT,
                   align="right")
        elif self.best:
            T.draw(surface, (rect.right - L.g(1), rect.y + 4),
                   S.CAMPAIGN_BEST.format(score=T.thousands(self.best)), theme.ACCENT,
                   align="right")
        else:
            T.draw(surface, (rect.right - L.g(1), rect.y + 4), S.CAMPAIGN_NOT_CLEARED,
                   theme.DIM, align="right")


class CampaignSelectScene(MenuScene):
    """Difficolta' e stage di partenza (solo quelli sbloccati)."""

    title = S.CAMPAIGN_TITLE

    def __init__(self, app):
        super().__init__(app)
        self.save = load_save()
        self._build(focus_stage=self.save.unlocked)

    def _build(self, focus_stage=None):
        sv = self.save
        difficulty = Choice(S.CAMPAIGN_DIFFICULTY, "difficulty",
                            [(d, S.DIFFICULTY_LABELS[d]) for d in DIFFICULTIES],
                            lambda: sv.difficulty, sv.set_difficulty)
        items = [difficulty, Label("")]
        for stage in STAGES:
            ok = sv.is_unlocked(stage.number)
            reason = None if ok else S.CAMPAIGN_LOCKED.format(n=stage.number - 1)
            items.append(StageButton(stage, sv.best(sv.difficulty, stage.number), ok, reason))
        focus = 2 + (focus_stage - 1) if focus_stage else None
        if self.form is None:
            self.form = Form(items, L.cell_rect(12, 8, 56, 2 * len(items)),
                             focus=focus if focus is not None else 2)
        else:
            self.form.set_items(items)

    def on_result(self, result):
        kind, key = result
        if kind == "changed" and key == "difficulty":
            self.save.save()
            self._build()
        elif kind == "activate" and key.startswith("stage_"):
            self.start(int(key.split("_")[1]))

    def start(self, number, seed=None):
        run = CampaignRun(self.save.difficulty, number, seed=seed)
        self.app.scenes.push(StageIntroScene(self.app, run))

    def resume(self):
        self.save = load_save()
        self._build()

    def update(self, dt):
        # sfondo: il bioma dello stage evidenziato (sulla difficolta' resta l'ultimo)
        stage = getattr(self.form.focused, "stage", None)
        if stage is not None:
            self.biome = stage.biome
        super().update(dt)

    def draw(self, surface):
        self.draw_background(surface)
        self.draw_title(surface)
        r = self.form.rect.inflate(L.g(4), L.g(2))
        theme.panel(surface, r, accent=theme.FOCUS)
        self.form.draw(surface)
        self.draw_description(surface, r.bottom + L.g(2))
        sv = self.save
        if sv.cleared(sv.difficulty):
            T.draw(surface, (L.W // 2, r.bottom + L.g(4)),
                   S.CAMPAIGN_CLEARED.format(difficulty=S.DIFFICULTY_LABELS[sv.difficulty]),
                   theme.GOOD, align="center")
        else:
            T.draw(surface, (L.W // 2, r.bottom + L.g(4)), S.CAMPAIGN_HINT, theme.MUTED,
                   align="center")
        self.draw_footer(surface)


# ── intro dello stage ──────────────────────────────────────

class StageIntroScene(Scene):
    """Titolo dello stage sul suo bioma; conferma (o il tempo) avvia la partita."""

    mouse = False

    def __init__(self, app, run):
        super().__init__(app)
        self.run = run
        self.stage = get_stage(run.stage)
        self.music = self.stage.music
        self.t = 0.0
        self.scroll = 0.0
        self.view = None

    def enter(self):
        self.view = self.app.world_view()
        bg = self.view.background
        if bg is not None:
            self.app.backdrop.lend(bg, self.stage.biome)
            bg.fixed(self.stage.biome, fade=False)
            bg.set_scroll_scale(1.0)

    def handle(self, action):
        if action in (inp.UI_CONFIRM, inp.PAUSE, inp.FIRE) or (
                isinstance(action, inp.UIEvent) and action.kind == inp.CLICK):
            self.start()

    def start(self):
        if self.app.scenes.top is self:
            self.app.scenes.replace(CampaignGameScene(self.app, self.run))

    def update(self, dt):
        self.t += dt
        self.scroll += 1.5 * dt / (1000 / 60)
        bg = self.view.background if self.view is not None else None
        if bg is not None:
            bg.update()
        if self.t >= INTRO_MS:
            self.start()

    def draw(self, surface):
        bg = self.view.background if self.view is not None else None
        if bg is not None:
            bg.draw(surface, self.scroll)
        else:
            surface.fill(theme.SHADOW)
        theme.fill_alpha(surface, surface.get_rect(), theme.SHADOW, 110)
        cx, cy = L.W // 2, L.H // 2
        k = min(1.0, self.t / 400.0)
        w = int(L.W * k)
        theme.fill_alpha(surface, (cx - w // 2, cy - L.g(6), w, L.g(11)), theme.SHADOW, 190)
        theme.glow_line(surface, cx - w // 2, cx + w // 2, cy - L.g(6))
        theme.glow_line(surface, cx - w // 2, cx + w // 2, cy + L.g(5))
        if k >= 1.0:
            st = self.stage
            T.draw(surface, (cx, cy - L.g(5)), S.STAGE_INTRO_TOP.format(n=st.number,
                                                                        total=STAGE_COUNT),
                   theme.FOCUS, align="center")
            T.draw(surface, (cx, cy - L.g(3)), st.name, theme.ACCENT, "big", align="center")
            T.draw(surface, (cx, cy), st.tagline, theme.TEXT, align="center")
            T.draw(surface, (cx, cy + L.g(2)),
                   S.STAGE_INTRO_BOSS.format(boss=BOSSES[st.boss].name), theme.BAD,
                   align="center")
            if int(self.t // 350) % 2 == 0:
                T.draw(surface, (cx, cy + L.g(8)), S.STAGE_INTRO_READY, theme.ACCENT,
                       "big", align="center")


# ── partita ────────────────────────────────────────────────

class CampaignGameScene(GameScene):
    """Uno stage della campagna su Game(mode='campaign')."""

    # La musica della campagna la decide la scena (brano dello stage, poi
    # Game.music sui boss): attributo semplice che mette in ombra la property
    # di GameScene (che legge GameAudio.track, la scelta dell'Endless).
    music = None

    def __init__(self, app, run):
        super().__init__(app, difficulty=run.difficulty, seed=run.seed, record=False)
        self.run = run
        self.stage = get_stage(run.stage)
        self.music = self.stage.music

    def make_game(self):
        from src.game import Game
        app = self.app
        run = self.run
        game = Game(screen=app.logical, record_for_ai=False, coop_ai=False,
                    sound=app.audio, input_manager=app.input, view=app.world_view(),
                    seed=run.seed, difficulty=run.difficulty, mode="campaign",
                    stage=run.stage, loadout=run.loadout)
        game.flashes = not app.settings.get("video", "reduced_flashes")
        return game

    def enter(self):
        # niente start_music: il brano e' quello della scena (on_stack_change)
        self.game = self.make_game()

    def _sync_music(self):
        want = self.game.music
        if want and want != self.music:
            self.music = want
            if self.app.scenes.top is self:
                self.app.on_stack_change()

    def update(self, dt):
        game = self.game
        game.update(dt)
        if not game.running:
            self.quit_to_menu()
            return
        self._sync_music()
        if game.stage_cleared and game.clear_steps >= CLEAR_HOLD_STEPS:
            self.on_stage_clear()
        elif game.game_over and game.game_over_steps >= GAME_OVER_HOLD_STEPS:
            self.on_game_over()

    def on_stage_clear(self):
        app = self.app
        run = self.run
        info = dict(self.game.clear_info or {})
        stage_score = self.game.score
        seconds = self.game.world.tick / 60.0
        kills = self.game.world.ships[0].total_kills
        run.advance(self.game)
        run.last_clear = info
        app.scenes.replace(StageClearScene(app, run, self.stage, stage_score, info,
                                           seconds, kills, self.game.hi_score))

    def on_game_over(self):
        if self.run.continues > 0:
            self.app.scenes.push(ContinueScene(self.app, self))
        else:
            self.finish_run()

    def continue_run(self):
        """Continue scelto: un continue in meno, si riparte dal checkpoint."""
        run = self.run
        run.continues -= 1
        run.continues_used += 1
        run.add_stats(self.game)
        self.game.continue_run(run.seed)
        self.music = self.game.music
        if self.app.scenes.top is self:
            self.app.on_stack_change()

    def finish_run(self):
        """Run finita senza continue: risultati della campagna."""
        from src.scenes.results import ResultsScene
        app = self.app
        run = self.run
        run.add_stats(self.game)
        summary = run.summary(self.game.score, self.game.hi_score)
        if app.scenes.top is not self:
            app.scenes.pop()
        app.scenes.replace(ResultsScene(app, summary, replay=self.replay_args()))

    def replay_args(self):
        return {"mode": "campaign", "difficulty": self.run.difficulty}

    def restart(self):
        # Restart della pausa: dall'ultimo checkpoint (Game.restart_stage);
        # il tentativo abbandonato resta nelle statistiche della run
        self.run.add_stats(self.game)
        self.game.restart_stage(self.run.seed)
        self.music = self.game.music
        self.app.on_stack_change()


# ── continue ───────────────────────────────────────────────

class ContinueScene(MenuScene):
    """CONTINUE? con il conto alla rovescia, sopra la partita ferma."""

    transparent = True
    music = ""      # silenzio durante il conto alla rovescia; il continue riprende il brano

    def __init__(self, app, game_scene):
        super().__init__(app)
        self.game_scene = game_scene
        self.t = 0.0
        self.form = Menu([Button(S.CONTINUE_YES, "yes"), Button(S.CONTINUE_NO, "no")],
                         L.centered(24, 4, row=26))

    @property
    def seconds_left(self):
        return max(0, CONTINUE_SECONDS - int(self.t // 1000))

    def on_back(self):
        pass

    def hints(self):
        return [(confirm_glyph(self.app), S.SELECT)]

    def on_result(self, result):
        kind, key = result
        if kind != "activate":
            return
        if key == "yes":
            # prima la partita dal checkpoint (brano dello stage), poi il pop
            # che lo fa ripartire
            self.game_scene.continue_run()
            self.app.scenes.pop(self)
        else:
            self.give_up()

    def give_up(self):
        if self.app.scenes.top is self:
            self.game_scene.finish_run()

    def update(self, dt):
        self.t += dt
        if self.t >= CONTINUE_SECONDS * 1000:
            self.give_up()

    def draw(self, surface):
        theme.veil(surface, 170)
        run = self.game_scene.run
        panel = L.centered(40, 22, row=9)
        theme.panel(surface, panel, accent=theme.BAD, alpha=240)
        cx = panel.centerx
        T.draw(surface, (cx, panel.y + L.g(1) + 4), S.CONTINUE_TITLE, theme.ACCENT, "big",
               align="center")
        T.digits(surface, (cx, panel.y + L.g(4)), self.seconds_left, 2, align="center", scale=3)
        left = run.continues
        T.draw(surface, (cx, panel.y + L.g(10)),
               S.CONTINUE_LAST if left == 1 else S.CONTINUE_LEFT.format(n=left),
               theme.WARN, align="center")
        game = self.game_scene.game
        where = S.CONTINUE_FROM_BOSS if game.checkpoint_loadout is not None \
            else S.CONTINUE_FROM_START
        T.draw(surface, (cx, panel.y + L.g(12)), where, theme.MUTED, align="center")
        T.draw(surface, (cx, panel.y + L.g(14)), S.CONTINUE_NOTE, theme.DIM, align="center")
        self.form.draw(surface)
        self.draw_footer(surface)


# ── fine stage ─────────────────────────────────────────────

class StageClearScene(MenuScene):
    """Riepilogo dello stage, salvataggio di record e sblocco, poi avanti."""

    music = ""      # silenzio: lo stinger stage_clear (S4) suona sull'evento

    def __init__(self, app, run, stage, score, info, seconds, kills, hi_score=0):
        super().__init__(app)
        self.run = run
        self.stage = stage
        self.score = score
        self.info = info
        self.seconds = seconds
        self.kills = kills
        self.hi_score = hi_score
        self.biome = stage.biome
        save = load_save()
        self.prev_unlocked = save.unlocked
        self.new_best = save.record_stage(run.difficulty, stage.number, score)
        if stage.number >= STAGE_COUNT:
            save.mark_cleared(run.difficulty)
        save.save()
        self.unlocked_now = save.unlocked > self.prev_unlocked
        self.unlocked = save.unlocked
        label = S.CLEAR_NEXT if stage.number < STAGE_COUNT else S.CLEAR_FINISH
        self.form = Menu([Button(label, "next")], L.centered(24, 2, row=33))

    def enter(self):
        bg = self.app.world_view().background
        self.app.backdrop.show(bg)
        if bg is not None and self.stage.number < STAGE_COUNT:
            # il bioma dello stage dopo si costruisce mentre si legge il riepilogo
            bg.prebuild(get_stage(self.stage.number + 1).biome)

    def title_text(self):
        return S.STAGE_CLEAR_TITLE.format(n=self.stage.number)

    def on_back(self):
        self.next()

    def on_result(self, result):
        if result[0] == "activate":
            self.next()

    def next(self):
        app = self.app
        run = self.run
        if self.stage.number >= STAGE_COUNT:
            app.scenes.replace(VictoryScene(app, run, self.score, self.hi_score))
        else:
            app.scenes.replace(StageIntroScene(app, run))

    def draw(self, surface):
        self.draw_background(surface)
        self.draw_title(surface, self.title_text())
        panel = L.centered(48, 22, row=7)
        theme.panel(surface, panel, accent=theme.ACCENT)
        cx = panel.centerx
        T.draw(surface, (cx, panel.y + L.g(1)), self.stage.name, theme.DIM, align="center")
        T.digits(surface, (cx, panel.y + L.g(3)), self.score, 7, align="center", scale=2)
        if self.new_best:
            T.draw(surface, (cx, panel.y + L.g(6)), S.CLEAR_NEW_BEST, theme.ACCENT,
                   align="center")
        info = self.info
        boss = info.get("boss")
        rows = [
            (S.CLEAR_BOSS, S.CLEAR_BOSS_ESCAPED if boss == "escaped" else S.CLEAR_BOSS_DOWN),
            (S.CLEAR_BONUS, T.thousands(info.get("bonus", 0))),
            (S.CLEAR_NO_MISS, S.CLEAR_NO_MISS_YES if info.get("no_miss") else S.CLEAR_NO_MISS_NO),
            (S.CLEAR_TIME, _fmt_time(self.seconds)),
            (S.CLEAR_KILLS, str(self.kills)),
        ]
        y = panel.y + L.g(8)
        x0, x1 = panel.x + L.g(8), panel.right - L.g(8)
        for label, value in rows:
            T.draw(surface, (x0, y), label, theme.MUTED)
            T.draw(surface, (x1, y), value, theme.TEXT, align="right")
            pygame.draw.line(surface, theme.LINE, (x0, y + 10), (x1, y + 10))
            y += L.g(2)
        if self.unlocked_now:
            T.draw(surface, (cx, panel.bottom + L.g(1)),
                   S.CLEAR_UNLOCKED.format(n=self.unlocked), theme.GOOD, align="center")
        self.form.draw(surface)
        self.draw_footer(surface)

    def hints(self):
        return [(confirm_glyph(self.app), S.CONFIRM)]


# ── vittoria ───────────────────────────────────────────────

class VictoryScene(MenuScene):
    """Finale dopo l'Eclipse: testo, punteggio finale, poi i risultati."""

    music = "title"     # il tema principale come finale (lo stinger victory e'
                        # gia' suonato sull'evento campaign_victory, S4)
    biome = STAGES[-1].biome

    def __init__(self, app, run, score, hi_score=0):
        super().__init__(app)
        self.run = run
        self.score = score
        self.hi_score = hi_score
        self.t = 0.0
        self.form = Menu([Button(S.VICTORY_CONTINUE, "continue")], L.centered(24, 2, row=36))

    def on_back(self):
        self.finish()

    def on_result(self, result):
        if result[0] == "activate":
            self.finish()

    def finish(self):
        from src.scenes.results import ResultsScene
        run = self.run
        run.stage = STAGE_COUNT
        summary = run.summary(self.score, self.hi_score, cleared=True)
        self.app.scenes.replace(ResultsScene(self.app, summary,
                                             replay={"mode": "campaign",
                                                     "difficulty": run.difficulty}))

    def update(self, dt):
        super().update(dt)
        self.t += dt

    def draw(self, surface):
        self.draw_background(surface)
        cx = L.W // 2
        T.draw(surface, (cx, L.g(5)), S.VICTORY_TITLE, theme.ACCENT, "big", align="center")
        w = T.width(S.VICTORY_TITLE, "big")
        theme.glow_line(surface, cx - w // 2 - L.g(4), cx + w // 2 + L.g(4), L.g(7))
        y = L.g(10)
        shown = int(self.t // 700) + 1
        for i, line in enumerate(S.VICTORY_LINES):
            if i < shown and line:
                T.draw(surface, (cx, y), line, theme.TEXT, align="center")
            y += L.g(2)
        panel = L.centered(36, 9, row=22)
        theme.panel(surface, panel, accent=theme.ACCENT)
        T.draw(surface, (cx, panel.y + L.g(1)), S.VICTORY_SCORE, theme.MUTED, align="center")
        T.digits(surface, (cx, panel.y + L.g(3)), self.score, 7, align="center", scale=2)
        T.draw(surface, (cx, panel.y + L.g(6) + 4),
               f"{S.DIFFICULTY_LABELS.get(self.run.difficulty, '')}   " +
               S.VICTORY_CONTINUES.format(n=self.run.continues_used), theme.DIM, align="center")
        self.form.draw(surface)
        self.draw_footer(surface)

    def hints(self):
        return [(confirm_glyph(self.app), S.CONFIRM), (back_glyph(self.app), S.BACK)]
