"""Spike M0: risoluzione logica 640x360 con pygame.SCALED e vsync sul display reale.

Uso (dalla root del repo):
    venv/Scripts/python.exe tools/spike_display.py           # display reale, 2 varianti DPI
    venv/Scripts/python.exe tools/spike_display.py --dummy   # solo driver dummy

Il processo principale lancia un sottoprocesso per ogni variante (le variabili
SDL vanno impostate prima di pygame.init e la consapevolezza DPI di Windows si
fissa una volta sola per processo):
  - "default": nessuna variabile SDL_WINDOWS_DPI_AWARENESS;
  - "permonitorv2": SDL_WINDOWS_DPI_AWARENESS=permonitorv2;
  - "dummy": SDL_VIDEODRIVER=dummy (sempre misurato, come riferimento CPU).

Ogni variante, con una finestra che si chiude da sola dopo ~9 s:
  1. apre set_mode((640, 360), SCALED, vsync=1) e riporta finestra, desktop,
     scala intera, driver video e renderer SDL (via ctypes su SDL2.dll);
  2. disegna per ~3 s una scena di prova a 640x360 (5 layer a scorrimento con
     alpha, 300 sprite 24x20, 300 blit additivi 32x32, bloom a 1/4 di
     risoluzione) misurando draw, flip e FPS effettivi;
  3. prova toggle_fullscreen per ~1 s e torna in finestra;
  4. prova il ripiego manuale: set_mode alla dimensione della finestra senza
     SCALED e transform.scale dalla surface logica, misurandone il costo.

I risultati (JSON per variante) finiscono in build/spike_display.md, lo
screenshot della surface logica in build/spike_display.png.
"""

import ctypes
import json
import math
import os
import random
import statistics
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD_DIR = os.path.join(ROOT, "build")
REPORT_PATH = os.path.join(BUILD_DIR, "spike_display.md")
SHOT_PATH = os.path.join(BUILD_DIR, "spike_display.png")

LOGICAL = (640, 360)
SCENE_SECONDS = 3.0
FULLSCREEN_SECONDS = 1.0
FALLBACK_SECONDS = 3.0
N_SPRITES = 300
N_ADDITIVE = 300
N_LAYERS = 5
BLOOM_DIV = 4  # bloom a 1/4 per lato: 160x90


# ---------------------------------------------------------------------------
# Informazioni SDL via ctypes (pygame non espone il nome del renderer)
# ---------------------------------------------------------------------------

class _SDLRendererInfo(ctypes.Structure):
    _fields_ = [
        ("name", ctypes.c_char_p),
        ("flags", ctypes.c_uint32),
        ("num_texture_formats", ctypes.c_uint32),
        ("texture_formats", ctypes.c_uint32 * 16),
        ("max_texture_width", ctypes.c_int),
        ("max_texture_height", ctypes.c_int),
    ]


_SDL_RENDERER_FLAGS = {
    0x1: "SOFTWARE", 0x2: "ACCELERATED", 0x4: "PRESENTVSYNC", 0x8: "TARGETTEXTURE",
}


def _load_sdl():
    """Carica la SDL2.dll distribuita con pygame-ce (None se non trovata)."""
    import pygame
    pg_dir = os.path.dirname(pygame.__file__)
    for name in ("SDL2.dll", "libSDL2-2.0.so.0", "libSDL2.dylib"):
        path = os.path.join(pg_dir, name)
        if os.path.exists(path):
            try:
                return ctypes.CDLL(path)
            except OSError:
                return None
    return None


def sdl_renderer_info():
    """Nome, flag, scala intera e dimensione logica del renderer della finestra."""
    sdl = _load_sdl()
    if sdl is None:
        return {"error": "SDL2.dll non trovata"}
    sdl.SDL_GetWindowFromID.restype = ctypes.c_void_p
    sdl.SDL_GetWindowFromID.argtypes = [ctypes.c_uint32]
    sdl.SDL_GetRenderer.restype = ctypes.c_void_p
    sdl.SDL_GetRenderer.argtypes = [ctypes.c_void_p]
    sdl.SDL_GetRendererInfo.restype = ctypes.c_int
    sdl.SDL_GetRendererInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(_SDLRendererInfo)]
    sdl.SDL_RenderGetIntegerScale.restype = ctypes.c_int
    sdl.SDL_RenderGetIntegerScale.argtypes = [ctypes.c_void_p]
    sdl.SDL_RenderGetLogicalSize.restype = None
    sdl.SDL_RenderGetLogicalSize.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int),
                                             ctypes.POINTER(ctypes.c_int)]
    sdl.SDL_GetHint.restype = ctypes.c_char_p
    sdl.SDL_GetHint.argtypes = [ctypes.c_char_p]
    hints = {}
    for h in (b"SDL_RENDER_SCALE_QUALITY", b"SDL_RENDER_DRIVER", b"SDL_RENDER_VSYNC",
              b"SDL_WINDOWS_DPI_AWARENESS", b"SDL_WINDOWS_DPI_SCALING"):
        v = sdl.SDL_GetHint(h)
        hints[h.decode()] = v.decode() if v else None
    # L'unica finestra del processo: gli id SDL partono da 1.
    for wid in range(1, 32):
        win = sdl.SDL_GetWindowFromID(wid)
        if not win:
            continue
        ren = sdl.SDL_GetRenderer(win)
        if not ren:
            return {"window_id": wid, "renderer": None, "hints": hints}
        info = _SDLRendererInfo()
        if sdl.SDL_GetRendererInfo(ren, ctypes.byref(info)) != 0:
            return {"window_id": wid, "renderer": "?", "hints": hints}
        lw, lh = ctypes.c_int(), ctypes.c_int()
        sdl.SDL_RenderGetLogicalSize(ren, ctypes.byref(lw), ctypes.byref(lh))
        flags = [n for b, n in _SDL_RENDERER_FLAGS.items() if info.flags & b]
        return {
            "window_id": wid,
            "renderer": info.name.decode() if info.name else None,
            "renderer_flags": flags,
            "integer_scale_hint": bool(sdl.SDL_RenderGetIntegerScale(ren)),
            "logical_size": [lw.value, lh.value],
            "max_texture": [info.max_texture_width, info.max_texture_height],
            "hints": hints,
        }
    return {"renderer": None, "hints": hints, "error": "nessuna finestra SDL"}


def windows_dpi_info():
    """Consapevolezza DPI del processo e DPI della finestra (solo Windows)."""
    if sys.platform != "win32":
        return {}
    out = {}
    try:
        user32 = ctypes.windll.user32
        ctx = user32.GetThreadDpiAwarenessContext()
        out["awareness"] = {0: "unaware", 1: "system", 2: "per-monitor"}.get(
            user32.GetAwarenessFromDpiAwarenessContext(ctx), "?")
        import pygame
        hwnd = pygame.display.get_wm_info().get("window")
        if hwnd:
            out["window_dpi"] = user32.GetDpiForWindow(hwnd)
            out["scale_percent"] = round(out["window_dpi"] / 96 * 100)
        # Risoluzione fisica del monitor principale (indipendente dalla DPI awareness).
        gdi32 = ctypes.windll.gdi32
        hdc = user32.GetDC(0)
        out["physical_primary"] = [gdi32.GetDeviceCaps(hdc, 118), gdi32.GetDeviceCaps(hdc, 117)]
        user32.ReleaseDC(0, hdc)
    except Exception as exc:  # solo diagnostica
        out["error"] = repr(exc)
    return out


# ---------------------------------------------------------------------------
# Scena di prova
# ---------------------------------------------------------------------------

class Scene:
    """Scena sintetica con il carico grafico previsto dal piano a 640x360."""

    def __init__(self, pygame):
        self.pg = pygame
        rng = random.Random(1234)
        w, h = LOGICAL
        self.t = 0
        # 5 layer a tutta larghezza con alpha per pixel (montagne/nubi stilizzate).
        self.layers = []
        for i in range(N_LAYERS):
            surf = pygame.Surface((w, h), pygame.SRCALPHA)
            base = 60 + i * 50
            col = (30 + i * 30, 40 + i * 25, 90 + i * 25, 120 + i * 25)
            pts = [(0, h)]
            for x in range(0, w + 32, 32):
                pts.append((x, base + rng.randint(-30, 30) + i * 20))
            pts.append((w, h))
            pygame.draw.polygon(surf, col, pts)
            for _ in range(40):
                pygame.draw.circle(surf, (255, 255, 255, 30 + i * 10),
                                   (rng.randrange(w), rng.randrange(h)), rng.randint(1, 3))
            self.layers.append((surf.convert_alpha(), 0.3 + i * 0.45))
        # Sprite 24x20 con alpha (4 varianti).
        self.sprite_imgs = []
        for k in range(4):
            s = pygame.Surface((24, 20), pygame.SRCALPHA)
            c = [(220, 60, 60), (60, 200, 90), (230, 200, 60), (120, 140, 255)][k]
            pygame.draw.polygon(s, c, [(0, 10), (23, 0), (18, 10), (23, 19)])
            pygame.draw.rect(s, (255, 255, 255), (8, 8, 4, 4))
            self.sprite_imgs.append(s.convert_alpha())
        self.sprites = [[rng.uniform(0, w), rng.uniform(0, h - 20), rng.uniform(0.5, 3.0),
                         rng.randrange(4)] for _ in range(N_SPRITES)]
        # Glow 32x32 per i blit additivi (colori premoltiplicati, nessun alpha).
        self.glow = pygame.Surface((32, 32))
        for r in range(16, 0, -1):
            v = int(255 * (1 - r / 16) ** 2)
            pygame.draw.circle(self.glow, (v, v // 2 + 40 * (v > 0), v // 4), (16, 16), r)
        self.glow = self.glow.convert()
        self.adds = [[rng.uniform(0, w), rng.uniform(0, h), rng.uniform(1.0, 5.0)]
                     for _ in range(N_ADDITIVE)]
        # Buffer emissivo e bloom a 1/4 per lato.
        self.emissive = pygame.Surface(LOGICAL).convert()
        self.small = pygame.Surface((w // BLOOM_DIV, h // BLOOM_DIV)).convert()
        self.big = pygame.Surface(LOGICAL).convert()
        self.timings = {"layers": [], "sprites": [], "additive": [], "bloom": []}

    def draw(self, target):
        pg = self.pg
        pc = time.perf_counter
        w, h = LOGICAL
        self.t += 1
        t0 = pc()
        target.fill((8, 10, 30))
        for surf, speed in self.layers:
            off = int(self.t * speed) % w
            target.blit(surf, (-off, 0))
            target.blit(surf, (w - off, 0))
        t1 = pc()
        imgs = self.sprite_imgs
        for s in self.sprites:
            s[0] -= s[2]
            if s[0] < -24:
                s[0] = w
            target.blit(imgs[s[3]], (int(s[0]), int(s[1])))
        t2 = pc()
        em = self.emissive
        em.fill((0, 0, 0))
        glow = self.glow
        add = pg.BLEND_ADD
        blits = []
        for a in self.adds:
            a[0] -= a[2]
            if a[0] < -32:
                a[0] = w
            blits.append((glow, (int(a[0]), int(a[1]))))
        em.fblits(blits, add)
        target.blit(em, (0, 0), special_flags=add)
        t3 = pc()
        pg.transform.smoothscale(em, self.small.get_size(), self.small)
        blurred = pg.transform.box_blur(self.small, 2)
        pg.transform.smoothscale(blurred, LOGICAL, self.big)
        target.blit(self.big, (0, 0), special_flags=add)
        t4 = pc()
        tm = self.timings
        tm["layers"].append(t1 - t0)
        tm["sprites"].append(t2 - t1)
        tm["additive"].append(t3 - t2)
        tm["bloom"].append(t4 - t3)
        return t4 - t0


def _ms(values):
    if not values:
        return None
    v = sorted(values)
    return {
        "mean": round(statistics.fmean(v) * 1000, 3),
        "p50": round(v[len(v) // 2] * 1000, 3),
        "p95": round(v[min(len(v) - 1, int(len(v) * 0.95))] * 1000, 3),
        "max": round(v[-1] * 1000, 3),
    }


def _pump(pygame):
    for ev in pygame.event.get():
        if ev.type == pygame.QUIT:
            return False
    return True


def run_loop(pygame, scene, seconds, present):
    """Disegna e presenta per `seconds`; ritorna statistiche di draw/present/FPS."""
    draws, presents = [], []
    n = 0
    start = time.perf_counter()
    while time.perf_counter() - start < seconds:
        if not _pump(pygame):
            break
        draws.append(scene.draw(present.surface))
        t0 = time.perf_counter()
        present()
        presents.append(time.perf_counter() - t0)
        n += 1
    elapsed = time.perf_counter() - start
    return {"frames": n, "seconds": round(elapsed, 3), "fps": round(n / elapsed, 2),
            "draw_ms": _ms(draws), "present_ms": _ms(presents)}


class _FlipPresenter:
    """Presenta la surface del display (modalità SCALED)."""

    def __init__(self, pygame):
        self.pg = pygame
        self.surface = pygame.display.get_surface()

    def __call__(self):
        self.pg.display.flip()


class _ManualScalePresenter:
    """Ripiego manuale: surface logica scalata a mano sulla finestra reale."""

    def __init__(self, pygame, logical, window):
        self.pg = pygame
        self.surface = logical
        self.window = window
        self.scale_times = []
        self.flip_times = []

    def __call__(self):
        pc = time.perf_counter
        t0 = pc()
        self.pg.transform.scale(self.surface, self.window.get_size(), self.window)
        t1 = pc()
        self.pg.display.flip()
        self.scale_times.append(t1 - t0)
        self.flip_times.append(pc() - t1)


# ---------------------------------------------------------------------------
# Variante (sottoprocesso)
# ---------------------------------------------------------------------------

def run_variant(label):
    if label == "dummy":
        os.environ["SDL_VIDEODRIVER"] = "dummy"
    os.environ["SDL_AUDIODRIVER"] = "dummy"
    if label == "permonitorv2":
        os.environ["SDL_WINDOWS_DPI_AWARENESS"] = "permonitorv2"
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    import pygame

    res = {"label": label, "pygame": pygame.version.ver,
           "sdl": ".".join(map(str, pygame.get_sdl_version()))}
    pygame.display.init()
    res["video_driver"] = pygame.display.get_driver()
    try:
        res["desktop_sizes"] = [list(s) for s in pygame.display.get_desktop_sizes()]
    except pygame.error as exc:
        res["desktop_sizes"] = repr(exc)
    pygame.display.set_caption("Yellow Star - spike display (si chiude da solo)")

    # 1. SCALED + vsync
    try:
        pygame.display.set_mode(LOGICAL, pygame.SCALED, vsync=1)
        res["scaled_vsync"] = True
    except pygame.error as exc:
        res["scaled_vsync"] = "errore: %s" % exc
        try:
            pygame.display.set_mode(LOGICAL, pygame.SCALED)
        except pygame.error as exc2:
            res["scaled"] = "errore: %s" % exc2
            pygame.display.set_mode(LOGICAL)
    surf = pygame.display.get_surface()
    win = list(pygame.display.get_window_size())
    res["surface_size"] = list(surf.get_size())
    res["window_size"] = win
    sx, sy = win[0] / LOGICAL[0], win[1] / LOGICAL[1]
    res["scale"] = [round(sx, 4), round(sy, 4)]
    res["integer_scale"] = sx == sy and sx == int(sx)
    res["sdl_renderer"] = sdl_renderer_info()
    res["windows_dpi"] = windows_dpi_info()
    for _ in range(10):  # lascia comparire la finestra prima di misurare
        _pump(pygame)
        pygame.display.flip()

    # 2. Scena di prova
    scene = Scene(pygame)
    res["scene"] = run_loop(pygame, scene, SCENE_SECONDS, _FlipPresenter(pygame))
    res["scene_breakdown_ms"] = {k: _ms(v) for k, v in scene.timings.items()}
    if label != "dummy" or not os.path.exists(SHOT_PATH):
        pygame.image.save(pygame.display.get_surface(), SHOT_PATH)
        res["screenshot"] = SHOT_PATH

    # Costo CPU puro del draw (senza present), per separarlo dall'attesa vsync.
    t0 = time.perf_counter()
    for _ in range(120):
        scene.draw(surf)
    res["draw_only_ms_mean"] = round((time.perf_counter() - t0) / 120 * 1000, 3)

    # 3. Fullscreen
    fs = {}
    try:
        fs["toggle_ret"] = pygame.display.toggle_fullscreen()
        fs["window_size_fullscreen"] = list(pygame.display.get_window_size())
        fs["surface_size_fullscreen"] = list(pygame.display.get_surface().get_size())
        fs["loop"] = run_loop(pygame, scene, FULLSCREEN_SECONDS, _FlipPresenter(pygame))
        fs["sdl_renderer_fullscreen"] = sdl_renderer_info().get("logical_size")
        fs["toggle_back_ret"] = pygame.display.toggle_fullscreen()
        # Lascia a SDL il tempo di ripristinare la finestra (eventi di resize).
        t_end = time.perf_counter() + 0.5
        while time.perf_counter() < t_end:
            _pump(pygame)
            pygame.display.flip()
        fs["window_size_after"] = list(pygame.display.get_window_size())
        fs["window_flags_after"] = {
            "fullscreen": bool(pygame.display.get_surface().get_flags() & pygame.FULLSCREEN),
            "is_fullscreen": getattr(pygame.display, "is_fullscreen", lambda: None)(),
        }
        fs["surface_size_after"] = list(pygame.display.get_surface().get_size())
        if fs["window_size_after"] != win:
            # SDL lascia la finestra alla dimensione del desktop: la si riporta
            # a mano alla dimensione iniziale tramite la Window di _sdl2.
            from pygame._sdl2.video import Window
            w = Window.from_display_module()
            w.size = tuple(win)
            w.position = pygame.WINDOWPOS_CENTERED
            t_end = time.perf_counter() + 0.3
            while time.perf_counter() < t_end:
                _pump(pygame)
                pygame.display.flip()
            fs["window_size_after_fix"] = list(pygame.display.get_window_size())
            fs["surface_size_after_fix"] = list(pygame.display.get_surface().get_size())
    except pygame.error as exc:
        fs["error"] = str(exc)
    res["fullscreen"] = fs

    # 4. Ripiego manuale: finestra reale senza SCALED + transform.scale
    fb = {}
    try:
        target = tuple(win) if win != list(LOGICAL) else (LOGICAL[0] * 2, LOGICAL[1] * 2)
        try:
            window = pygame.display.set_mode(target, vsync=1)
            fb["vsync"] = True
        except pygame.error as exc:
            fb["vsync"] = "errore: %s" % exc
            window = pygame.display.set_mode(target)
        fb["window_size"] = list(pygame.display.get_window_size())
        fb["sdl_renderer"] = sdl_renderer_info().get("renderer")
        logical = pygame.Surface(LOGICAL).convert()
        pres = _ManualScalePresenter(pygame, logical, window)
        fb["loop"] = run_loop(pygame, scene, FALLBACK_SECONDS, pres)
        fb["scale_ms"] = _ms(pres.scale_times)
        fb["flip_ms"] = _ms(pres.flip_times)
    except pygame.error as exc:
        fb["error"] = str(exc)
    res["fallback"] = fb

    pygame.display.quit()
    pygame.quit()
    return res


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------

def _fmt(stat):
    if not stat:
        return "-"
    return "%.2f / %.2f / %.2f" % (stat["mean"], stat["p95"], stat["max"])


def write_report(results, notes):
    lines = ["# Spike display: 640x360 + SCALED + vsync", "",
             "Generato da `tools/spike_display.py` il %s." % time.strftime("%Y-%m-%d %H:%M"),
             "Tempi in ms: media / p95 / max.", ""]
    lines += notes
    for r in results:
        lines.append("## Variante `%s`" % r.get("label"))
        lines.append("")
        if "error" in r:
            lines += ["Errore: `%s`" % r["error"], ""]
            continue
        ren = r.get("sdl_renderer", {})
        sc, fs, fb = r.get("scene", {}), r.get("fullscreen", {}), r.get("fallback", {})
        rows = [
            ("pygame / SDL", "%s / %s" % (r.get("pygame"), r.get("sdl"))),
            ("driver video", r.get("video_driver")),
            ("renderer SDL", "%s %s" % (ren.get("renderer"), ren.get("renderer_flags", ""))),
            ("hint", ren.get("hints")),
            ("DPI Windows", r.get("windows_dpi")),
            ("desktop (get_desktop_sizes)", r.get("desktop_sizes")),
            ("SCALED + vsync", r.get("scaled_vsync")),
            ("surface logica", r.get("surface_size")),
            ("finestra reale", r.get("window_size")),
            ("scala / intera", "%s / %s" % (r.get("scale"), r.get("integer_scale"))),
            ("logical size renderer", ren.get("logical_size")),
            ("FPS scena (%d frame)" % sc.get("frames", 0), sc.get("fps")),
            ("draw scena", _fmt(sc.get("draw_ms"))),
            ("flip scena", _fmt(sc.get("present_ms"))),
            ("draw senza present (120 frame)", r.get("draw_only_ms_mean")),
            ("fullscreen: finestra", fs.get("window_size_fullscreen", fs.get("error"))),
            ("fullscreen: FPS / flip", "%s / %s" % (fs.get("loop", {}).get("fps"),
                                                     _fmt(fs.get("loop", {}).get("present_ms")))),
            ("ritorno in finestra", fs.get("window_size_after")),
            ("ritorno dopo Window.size", fs.get("window_size_after_fix", "-")),
            ("ripiego: finestra / vsync", "%s / %s" % (fb.get("window_size"), fb.get("vsync"))),
            ("ripiego: renderer", fb.get("sdl_renderer")),
            ("ripiego: FPS", fb.get("loop", {}).get("fps")),
            ("ripiego: transform.scale", _fmt(fb.get("scale_ms"))),
            ("ripiego: flip", _fmt(fb.get("flip_ms"))),
        ]
        lines += ["| voce | valore |", "|---|---|"]
        lines += ["| %s | %s |" % (k, str(v).replace("|", "/")) for k, v in rows]
        lines.append("")
        bd = r.get("scene_breakdown_ms", {})
        lines.append("Dettaglio draw: " + ", ".join("%s %s" % (k, _fmt(v)) for k, v in bd.items()))
        lines += ["", "<details><summary>JSON</summary>", "", "```json",
                  json.dumps(r, indent=1), "```", "", "</details>", ""]
    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "--variant":
        print("SPIKE_JSON " + json.dumps(run_variant(sys.argv[2])), flush=True)
        return
    os.makedirs(BUILD_DIR, exist_ok=True)
    labels = ["dummy"] if "--dummy" in sys.argv else ["default", "permonitorv2", "dummy"]
    results, notes = [], []
    for label in labels:
        env = {k: v for k, v in os.environ.items()
               if k not in ("SDL_VIDEODRIVER", "SDL_WINDOWS_DPI_AWARENESS")}
        print("== variante %s" % label, flush=True)
        # Il driver video si sceglie solo nel sottoprocesso (dummy o reale).
        proc = subprocess.run([sys.executable, os.path.abspath(__file__), "--variant", label],
                              cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
        data = None
        for line in proc.stdout.splitlines():
            if line.startswith("SPIKE_JSON "):
                data = json.loads(line[len("SPIKE_JSON "):])
        if data is None:
            data = {"label": label, "error": (proc.stderr or proc.stdout)[-2000:]}
            if label != "dummy":
                notes.append("- Display reale non disponibile per `%s`." % label)
        sc = data.get("scene", {})
        print("   finestra %s, scala %s, FPS %s, draw %s ms" % (
            data.get("window_size"), data.get("scale"), sc.get("fps"),
            (sc.get("draw_ms") or {}).get("mean")), flush=True)
        results.append(data)
    if notes:
        notes.append("")
    write_report(results, notes)
    print("report: %s\nscreenshot: %s" % (REPORT_PATH, SHOT_PATH))


if __name__ == "__main__":
    main()
