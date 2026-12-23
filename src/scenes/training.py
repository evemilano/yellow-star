"""Training dall'AI Lab: TrainingScene, TrainerUI e le schermate del trainer.

TRAIN FAST usa PpoTrainer (src/ppo_trainer.py), TRAIN WATCH NeatTrainer
(src/neat_trainer.py). Il trainer e' bloccante e non disegna: riceve una
`TrainerUI` con
- `poll()`: svuota gli eventi con l'unico `App.pump()` e ritorna i comandi
  ('stop' per Esc/indietro/chiusura, 'dashboard' per il tasto D);
- `present(vm)`: disegna un view model (dict di dati) sulla surface logica
  640x360 e fa l'unico `App.present()`.

View model ('kind'):
- 'stats': schermata del training senza video (fase, record, grafico della
  fitness; con `method` 'ppo' partite di allenamento e ultima sfida al
  record, altrimenti popolazione e specie);
- 'game': partita del training visuale (`env`: GameEnv con render; il
  disegno usa il suo WorldView) con le barre di generazione e genoma;
- 'validation': avanzamento della validazione nel training visuale.

Tutto col kit UI (font bitmap, palette): niente finestra 1280x720 ne' SysFont.
"""

import math
import traceback

import pygame

from src import input as inp
from src import strings as S
from src.app import Scene
from src.ui import layout as L
from src.ui import text as T
from src.ui import theme
from src.ui.widgets import draw_hints

C = theme.C


def fmt_time(seconds):
    """'45s', '12m 03s', '1h 23m'."""
    seconds = max(0, int(seconds))
    if seconds < 60:
        return f"{seconds}s"
    m, s = divmod(seconds, 60)
    if m < 60:
        return f"{m}m {s:02d}s"
    h, m = divmod(m, 60)
    return f"{h}h {m:02d}m"


def fmt_num(value, decimals=0):
    if value is None or (isinstance(value, float) and not math.isfinite(value)):
        return S.TRAINING_NA
    return f"{value:,.{decimals}f}"


def _hints(app):
    return [("D", S.TRAINING_KEYS_DASH), (app.input.glyph(inp.UI_BACK), S.TRAINING_KEYS_STOP)]


# ── schermata delle statistiche ────────────────────────────

def draw_stats(surface, vm, app=None):
    surface.fill(C["n1"])
    for y in range(0, L.H, L.g(4)):       # griglia di fondo appena visibile
        surface.fill(C["n2"], (0, y, L.W, 1))
    x0, x1 = L.g(2), L.W - L.g(2)
    title = S.TRAINING_TITLE_FAST if vm.get("headless", True) else S.TRAINING_TITLE_WATCH
    T.draw(surface, (x0, L.g(1) + 4), title, theme.ACCENT, "big")
    ppo = vm.get("method") == "ppo"
    sub = [(S.TRAINING_ITERATION if ppo else S.TRAINING_GENERATION).format(gen=vm["generation"]),
           S.TRAINING_SESSION.format(time=fmt_time(vm.get("session_seconds", 0)))]
    if vm.get("gens_per_min"):
        sub.append((S.TRAINING_ITERATION_RATE if ppo else S.TRAINING_RATE).format(rate=fmt_num(vm["gens_per_min"], 1)))
    T.draw(surface, (x1, L.g(1) + 5), "   ".join(sub), theme.MUTED, align="right")

    # Fase e avanzamento
    phase, done, total = vm.get("phase"), vm.get("done", 0), vm.get("total", 0)
    T.draw(surface, (x0, L.g(4)), S.TRAINING_PHASES.get(phase, S.TRAINING_NA), theme.TEXT)
    if total:
        T.draw(surface, (x1, L.g(4)), f"{done} / {total}", theme.MUTED, align="right")
    bar = pygame.Rect(x0, L.g(5) + 3, x1 - x0, 5)
    surface.fill(C["n3"], bar)
    if total:
        val = phase in ("validazione", "conferma", "rivalutazione")
        surface.fill(theme.INFO if val else theme.GOOD,
                     (bar.x, bar.y, max(2, int(bar.width * done / total)), bar.height))

    _draw_tiles(surface, vm, pygame.Rect(x0, L.g(7), x1 - x0, L.g(9)))
    _draw_chart(surface, vm.get("chart") or [], pygame.Rect(x0, L.g(17), x1 - x0, L.g(22) + 4),
                ppo)

    fr = L.FOOTER
    path = vm.get("dashboard_path", "")
    if path:
        T.draw(surface, (fr.x, fr.y + 4), T.fit(path, L.g(40)), theme.DIM)
    if app is not None:
        draw_hints(surface, fr, _hints(app))


def _tile(surface, rect, title, value, vcolor, line1, line2, color2):
    theme.panel(surface, rect)
    T.draw(surface, (rect.x + L.g(1), rect.y + L.g(1) - 2), title, theme.DIM)
    T.draw(surface, (rect.x + L.g(1), rect.y + L.g(3) - 2), value, vcolor, "big")
    T.draw(surface, (rect.x + L.g(1), rect.y + L.g(5) + 2), T.fit(line1, rect.width - L.g(2)),
           theme.MUTED)
    T.draw(surface, (rect.x + L.g(1), rect.y + L.g(7) - 1), T.fit(line2, rect.width - L.g(2)),
           color2)


def _draw_tiles(surface, vm, rect):
    cols = L.columns(rect, (1, 1, 1, 1), gap=L.g(1))
    # 1. Record di validazione
    kind, delta = vm.get("record_delta", ("waiting", None))
    line2, c2 = {
        "waiting": (S.TRAINING_WAITING, theme.DIM),
        "first": (S.TRAINING_FIRST, theme.GOOD),
        "improved": (S.TRAINING_IMPROVED.format(delta=fmt_num(delta)), theme.GOOD),
        "none": (S.TRAINING_NO_NEW, theme.DIM),
    }.get(kind, ("", theme.DIM))
    _tile(surface, cols[0], S.TRAINING_RECORD, fmt_num(vm.get("record")), theme.ACCENT,
          S.TRAINING_RECORD_SUB.format(n=vm.get("confirmation_seeds", 0)), line2, c2)
    # 2. Il record in partita
    rs = vm.get("record_stats")
    if rs:
        _tile(surface, cols[1], S.TRAINING_RECORD_PLAY, fmt_num(rs["score"]), theme.TEXT,
              S.TRAINING_RECORD_PLAY_SUB.format(surv=fmt_num(rs["surv"]),
                                                level=fmt_num(rs["level"], 1)),
              S.TRAINING_RECORD_PLAY_SUB2.format(kills=fmt_num(rs["kills"]),
                                                 lives=fmt_num(rs["lives_lost"], 1)),
              theme.DIM)
    else:
        _tile(surface, cols[1], S.TRAINING_RECORD_PLAY, S.TRAINING_NA, theme.TEXT, "", "",
              theme.DIM)
    # 3. Popolazione (NEAT) o partite di allenamento (PPO)
    ppo = vm.get("method") == "ppo"
    tr = vm.get("trend")
    if vm.get("pop_mean") is None:
        trend, ct = "", theme.DIM
    elif tr is None:
        wait = S.TRAINING_GAMES_WAIT if ppo else S.TRAINING_TREND_WAIT
        trend, ct = wait.format(n=vm.get("trend_wait", 0)), theme.DIM
    elif tr[0] >= 2:
        trend, ct = S.TRAINING_TREND_UP.format(pct=f"{tr[1]:+.0f}%"), theme.GOOD
    elif tr[0] <= -2:
        trend, ct = S.TRAINING_TREND_DOWN.format(pct=f"{tr[1]:+.0f}%"), theme.BAD
    else:
        trend, ct = S.TRAINING_TREND_FLAT, theme.DIM
    sub = (S.TRAINING_GAMES_SUB.format(n=T.thousands(vm.get("games", 0))) if ppo
           else S.TRAINING_POP_SUB)
    _tile(surface, cols[2], S.TRAINING_GAMES if ppo else S.TRAINING_POP,
          fmt_num(vm.get("pop_mean")), theme.TEXT, sub, trend, ct)
    if ppo:
        _draw_check(surface, vm.get("check") or {}, cols[3])
        return
    # 4. Specie
    sp = vm.get("species")
    if sp:
        warn = sp["max_stag"] >= sp["limit"] - 3
        _tile(surface, cols[3], S.TRAINING_SPECIES, str(sp["n"]), theme.TEXT,
              S.TRAINING_SPECIES_SUB.format(t=fmt_num(sp["threshold"], 3)),
              S.TRAINING_SPECIES_SUB2.format(stag=sp["max_stag"], limit=sp["limit"]),
              theme.BAD if warn else theme.DIM)
    else:
        _tile(surface, cols[3], S.TRAINING_SPECIES, S.TRAINING_NA, theme.TEXT, "", "", theme.DIM)


def _draw_check(surface, check, rect):
    """Ultima sfida al record della rete in allenamento (PPO)."""
    last = check.get("last")
    value, line, color = S.TRAINING_NA, S.TRAINING_CHECK_NONE, theme.TEXT
    if last:
        value, line = fmt_num(last["estimate"]), ""
        if last["gain"] is not None:
            line = S.TRAINING_CHECK_GAIN.format(gain=f"{last['gain']:+,.0f}")
        color = theme.GOOD if last["won"] else theme.TEXT
    _tile(surface, rect, S.TRAINING_CHECK, value, color, line,
          S.TRAINING_CHECK_NEXT.format(n=check.get("next", 0)), theme.DIM)


_LEGEND_COLORS = {"good": theme.GOOD, "info": theme.INFO, "accent": theme.ACCENT}


def _draw_chart(surface, chart, rect, ppo=False):
    """Andamento: record (gradini), migliore della selezione o sfida al record
    (punti), media mobile."""
    theme.panel(surface, rect)
    T.draw(surface, (rect.x + L.g(1), rect.y + L.g(1) - 2), S.TRAINING_PPO_CHART if ppo else S.TRAINING_CHART,
           theme.DIM)
    x = rect.right - L.g(1)
    for label, key in reversed(S.TRAINING_PPO_LEGEND if ppo else S.TRAINING_LEGEND):
        x -= T.width(label)
        T.draw(surface, (x, rect.y + L.g(1) - 2), label, theme.MUTED)
        x -= 8
        surface.fill(_LEGEND_COLORS[key], (x, rect.y + L.g(1) + 1, 5, 2))
        x -= L.g(2)
    if len(chart) < 2:
        T.draw(surface, rect.center,
               S.TRAINING_PPO_CHART_EMPTY if ppo else S.TRAINING_CHART_EMPTY, theme.DIM,
               align="center")
        return
    gens = [c[0] for c in chart]
    means = [c[1] for c in chart]
    rolling = [sum(means[max(0, i - 9):i + 1]) / len(means[max(0, i - 9):i + 1])
               for i in range(len(means))]
    records = [c[2] for c in chart]
    vals = [c[3] for c in chart]
    ys = [v for v in rolling + records + vals if v is not None and math.isfinite(v)]
    lo, hi = min(ys), max(ys)
    if hi - lo < 1:
        lo, hi = lo - 1, hi + 1
    raw = (hi - lo) / 4
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if raw <= m * mag + 1e-9)
    lo, hi = math.floor(lo / step) * step, math.ceil(hi / step) * step
    ticks = int(round((hi - lo) / step))
    plot = pygame.Rect(rect.x + L.g(6), rect.y + L.g(3), rect.width - L.g(8), rect.height - L.g(5))
    g0, g1 = gens[0], gens[-1]

    def px(g):
        return plot.x + (g - g0) / max(1, g1 - g0) * plot.width

    def py(v):
        return plot.bottom - (v - lo) / (hi - lo) * plot.height

    for i in range(ticks + 1):
        v = lo + step * i
        y = py(v)
        pygame.draw.line(surface, C["n3"], (plot.x, y), (plot.right, y))
        T.draw(surface, (plot.x - 4, y - 3), fmt_num(v, 0 if step >= 1 else 1), theme.DIM,
               align="right")
    for g, align in ((g0, "left"), ((g0 + g1) // 2, "center"), (g1, "right")):
        T.draw(surface, (px(g), plot.bottom + 4), f"{g}", theme.DIM, align=align)
    pts = [(px(g), py(v)) for g, v in zip(gens, rolling)]
    pygame.draw.lines(surface, theme.ACCENT, False, pts, 2)
    for g, v in zip(gens, vals):
        if v is not None and math.isfinite(v):
            surface.fill(theme.INFO, (int(px(g)) - 1, int(py(v)) - 1, 3, 3))
    stair = []
    for g, v in zip(gens, records):
        if v is None or not math.isfinite(v):
            continue
        if stair:
            stair.append((px(g), stair[-1][1]))
        stair.append((px(g), py(v)))
    if len(stair) > 1:
        pygame.draw.lines(surface, theme.GOOD, False, stair, 2)


# ── training visuale ───────────────────────────────────────

def draw_game(surface, vm, app=None):
    env = vm["env"]

    def overlay(surf):
        theme.fill_alpha(surf, (0, 0, L.W, L.g(2) + 4), theme.SHADOW, 170)
        T.draw(surf, (L.g(1), 6), S.TRAINING_GAME_TOP.format(
            gen=vm["generation"], genome=vm["genome"], total=vm["total"],
            ep=vm["episode"], eps=vm["episodes"]), theme.ACCENT)
        right = S.TRAINING_GAME_RECORD.format(record=fmt_num(vm.get("record")))
        if vm.get("sessions"):
            right = S.TRAINING_GAME_SESSIONS.format(n=vm["sessions"]) + "   " + right
        T.draw(surf, (L.W - L.g(1), 6), right, theme.TEXT, align="right")
        theme.fill_alpha(surf, (0, L.H - L.g(2) - 4, L.W, L.g(2) + 4), theme.SHADOW, 170)
        T.draw(surf, (L.g(1), L.H - L.g(2) + 1), S.TRAINING_GAME_BOTTOM.format(
            score=T.thousands(env.score), lives=env.player.lives,
            level=env.level_manager.level, frame=vm["frame"]), theme.GOOD)
        if app is not None:
            draw_hints(surf, pygame.Rect(0, L.H - L.g(2) - 3, L.W - L.g(1), L.g(2)), _hints(app))

    env.view.draw(surface, env.world, overlay=overlay)


def draw_validation(surface, vm, app=None):
    surface.fill(C["n1"])
    cx, cy = L.W // 2, L.H // 2
    phase = S.TRAINING_PHASE_SHORT.get(vm.get("phase"), S.TRAINING_PHASE_SHORT["validazione"])
    T.draw(surface, (cx, cy - L.g(4)), S.TRAINING_VALIDATION.format(gen=vm["generation"],
                                                                     phase=phase),
           theme.ACCENT, "big", align="center")
    T.draw(surface, (cx, cy - L.g(1)), S.TRAINING_VALIDATION_COUNT.format(
        done=vm["done"], total=vm["total"]), theme.TEXT, align="center")
    bar = pygame.Rect(cx - L.g(20), cy + L.g(1), L.g(40), 5)
    surface.fill(C["n3"], bar)
    if vm["total"]:
        surface.fill(theme.INFO, (bar.x, bar.y, int(bar.width * vm["done"] / vm["total"]), 5))
    T.draw(surface, (cx, cy + L.g(3)), S.TRAINING_GAME_RECORD.format(
        record=fmt_num(vm.get("record"))), theme.MUTED, align="center")
    if app is not None:
        draw_hints(surface, L.FOOTER, _hints(app))


def draw_starting(surface, app=None, headless=True):
    surface.fill(C["n1"])
    T.draw(surface, (L.W // 2, L.H // 2 - 4), S.TRAINING_STARTING, theme.ACCENT, "big",
           align="center")


DRAW = {"stats": draw_stats, "game": draw_game, "validation": draw_validation}


class TrainerUI:
    """I/O del trainer sull'App: un solo pump di eventi e un solo flip."""

    def __init__(self, app):
        self.app = app
        self.frames = 0

    def poll(self):
        cmds = set()
        for event, actions in self.app.pump():
            if event is not None and event.type == pygame.KEYDOWN and event.key == pygame.K_d:
                cmds.add("dashboard")
            if inp.UI_BACK in actions or inp.PAUSE in actions:
                cmds.add("stop")
        if not self.app.running:
            cmds.add("stop")
        return cmds

    def present(self, vm):
        surf = self.app.logical
        DRAW[vm["kind"]](surf, vm, self.app)
        self.frames += 1
        self.app.present()


class TrainingScene(Scene):
    """Lancia il training bloccante al primo update; alla fine torna all'AI Lab."""

    music = ""
    mouse = False

    def __init__(self, app, headless=True, trainer_factory=None):
        super().__init__(app)
        self.headless = headless
        self.started = False
        self.trainer_factory = trainer_factory

    def update(self, dt):
        if self.started:
            return
        self.started = True
        app = self.app
        ui = TrainerUI(app)
        draw_starting(app.logical, app, self.headless)
        app.present()
        try:
            if self.trainer_factory is not None:
                trainer = self.trainer_factory(ui)
            elif self.headless:
                from src.ppo_trainer import PpoTrainer
                trainer = PpoTrainer(ui=ui)
            else:
                from src.neat_trainer import NeatTrainer
                trainer = NeatTrainer(ui=ui)
            trainer.train(headless=self.headless)
            app.toast(S.TRAINING_STOPPED, theme.GOOD)
        except Exception:  # il training non deve chiudere il gioco
            traceback.print_exc()
            app.toast(S.TRAINING_ERROR, theme.BAD)
        app.input.clear_pulses()
        app.scenes.pop(self)

    def draw(self, surface):
        draw_starting(surface, self.app, self.headless)
