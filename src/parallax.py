"""Gestore dello sfondo: i 7 biomi neon (src/gfx/biomes/) in rotazione o fissi.

`BiomeBackground` ha lo stesso contratto di un bioma per il Renderer
(`draw(target, scroll, offset)`), quindi src/gfx/view.py lo passa come
`background`. Modalita':
- **rotazione** (Endless): dopo `duration` passi passa al bioma successivo
  di `order` con una dissolvenza di `fade` passi; il successivo e' costruito
  in un thread `lead` passi prima (le `build()` usano solo il proprio RNG e
  non chiamano `convert()`: la fa `prepare()` qui, nel thread principale);
- **fisso** (`fixed(name)`, la campagna): resta sul bioma dato; `set_biome`
  lo cambia con la dissolvenza (lo usa anche l'evento `biome_change`).

`update()` avanza di un passo di simulazione (lo chiama `WorldView.step`:
in pausa e durante l'hit-stop lo sfondo resta fermo); `draw` non alloca.
`set_scroll_scale(f)` rallenta o ferma lo scorrimento (arene dei boss) con
un'accelerazione morbida: lo sfondo integra lo scroll ricevuto moltiplicato
per il fattore corrente, cosi' il cambio non fa salti.

Tempi in passi di simulazione (60 al secondo): 60 s per bioma, 3 s di
dissolvenza, prebuild 10 s prima. I biomi costruiti restano in una cache
di al massimo 2 (corrente e successivo).
"""

import sys
import threading

import pygame

from src.gfx import biomes

FPS = 60
BIOME_TICKS = 60 * FPS
FADE_TICKS = 3 * FPS
PREBUILD_LEAD = 10 * FPS
# Durante una build il thread cede il GIL ogni 0.5 ms (invece di 5): il disegno
# lo riprende piu' volte a frame e con 5 ms per volta il frame durava decine di ms
BUILD_SWITCH_S = 0.0005
_SWITCH_S = sys.getswitchinterval()
SCALE_RATE = 0.02     # variazione massima del fattore di scorrimento per passo


class BiomeBackground:
    def __init__(self, seed=0, biome=None, order=biomes.NAMES, duration=BIOME_TICKS,
                 fade=FADE_TICKS, lead=PREBUILD_LEAD, threaded=True):
        """`biome`: None = rotazione da `order[0]`; un nome = fisso su quel bioma."""
        biomes.preload()
        self.seed = seed
        self.order = tuple(order)
        self.duration = max(1, duration)
        self.fade = max(1, fade)
        self.lead = max(0, min(lead, self.duration - 1))
        self.threaded = threaded
        self.rotate = biome is None
        self._start = biome         # bioma di partenza (None = rotazione)
        self.tick = 0               # passi dall'inizio (animazioni)
        self._since = 0             # passi sul bioma corrente
        self._lock = threading.Lock()
        self._ready = {}            # nome -> bioma costruito (non preparato)
        self._threads = {}          # nome -> thread di build in corso
        self._cache = {}            # nome -> bioma preparato
        self.scale = 1.0
        self._target_scale = 1.0
        self._scroll = 0.0          # scroll integrato col fattore
        self._last_scroll = None
        self._buf = None            # surface della dissolvenza
        self.next = None            # bioma in arrivo (dissolvenza in corso)
        self._fade_t = 0
        self._pending = None        # nome richiesto, in attesa della build
        name = biome if biome is not None else self.order[0]
        self.current = self._get_now(name)

    # ------------------------------------------------------------------
    # Costruzione
    # ------------------------------------------------------------------
    def _seed_for(self, name):
        return self.seed * 7919 + biomes.NAMES.index(name) * 104729

    def _get_now(self, name):
        """Bioma preparato, costruito subito se serve (nel thread chiamante)."""
        b = self._cache.get(name)
        if b is None:
            t = self._threads.pop(name, None)
            if t is not None:
                t.join()        # build gia' avviata: si aspetta, non si rifa'
            with self._lock:
                b = self._ready.pop(name, None)
            if b is None:
                b = biomes.make(name, self._seed_for(name)).build()
            b.prepare()
            self._cache[name] = b
        return b

    def prebuild(self, name):
        """Avvia la build di `name` (in un thread se `threaded`)."""
        if name in self._cache or name in self._threads:
            return
        with self._lock:
            if name in self._ready:
                return
        if not self.threaded:
            b = biomes.make(name, self._seed_for(name)).build()
            with self._lock:
                self._ready[name] = b
            return

        def job():
            sys.setswitchinterval(BUILD_SWITCH_S)
            try:
                b = biomes.make(name, self._seed_for(name)).build()
            finally:
                sys.setswitchinterval(_SWITCH_S)
            with self._lock:
                self._ready[name] = b

        t = threading.Thread(target=job, name=f"biome-{name}", daemon=True)
        self._threads[name] = t
        t.start()

    def _is_built(self, name):
        if name in self._cache:
            return True
        with self._lock:
            done = name in self._ready
        if done:
            self._threads.pop(name, None)
        return done

    @property
    def building(self):
        """True se una build e' in corso in un thread."""
        return any(t.is_alive() for t in self._threads.values())

    def wait(self):
        """Attende le build in corso (test e anteprime)."""
        for t in list(self._threads.values()):
            t.join()

    def _trim_cache(self):
        keep = {self.current.name}
        if self.next is not None:
            keep.add(self.next.name)
        for name in list(self._cache):
            if name not in keep:
                del self._cache[name]
        # build finite ma non piu' richieste (prebuild del successivo
        # superato da un set_biome): senza questa pulizia `_ready` tratteneva
        # fino a 7 biomi costruiti. Una build ancora in corso resta: il suo
        # thread e' in `_threads` e `prebuild` non la rilancia.
        if self._pending is not None:
            keep.add(self._pending)
        if self.rotate:
            keep.add(self.next_name())
        with self._lock:
            for name in list(self._ready):
                if name not in keep:
                    del self._ready[name]
                    self._threads.pop(name, None)

    # ------------------------------------------------------------------
    # Controllo
    # ------------------------------------------------------------------
    @property
    def name(self):
        return self.current.name

    @property
    def target(self):
        """Il bioma su cui lo sfondo si sta portando (o resta)."""
        if self._pending is not None:
            return self._pending
        return self.next.name if self.next is not None else self.current.name

    def next_name(self):
        order = self.order
        cur = self.target
        i = order.index(cur) if cur in order else -1
        return order[(i + 1) % len(order)]

    def fixed(self, name, fade=True):
        """Modalita' fissa sul bioma `name` (campagna)."""
        self.rotate = False
        self.set_biome(name, fade=fade)

    def rotating(self, start=None):
        """Torna alla rotazione (Endless), dal bioma corrente o da `start`."""
        self.rotate = True
        self._since = 0
        if start is not None:
            self.set_biome(start)

    def restart(self, biome=None):
        """Nuova partita: torna subito al bioma iniziale e alla modalita' di
        partenza (rotazione da `order[0]` o fisso), senza dissolvenza. Con
        `biome` (campagna) va diretto li', fisso, senza costruire l'iniziale."""
        biome = biome or self._start
        self.rotate = biome is None
        self.set_biome(biome or self.order[0], fade=False)
        self._since = 0

    def set_biome(self, name, fade=True):
        """Porta lo sfondo su `name`: dissolvenza appena e' costruito (con
        `fade=False` cambia subito, costruendolo se serve)."""
        if name not in biomes.NAMES:
            raise ValueError(f"bioma sconosciuto: {name!r}")
        if name == self.target:
            return
        if name == self.current.name and self.next is None:
            self._pending = None      # richiesta annullata prima della build
            self._trim_cache()
            return
        if not fade:
            self.current = self._get_now(name)
            self.next = None
            self._pending = None
            self._since = 0
            self._trim_cache()
            return
        self._pending = name
        self._trim_cache()      # le build delle richieste superate
        self.prebuild(name)

    def adopt(self, biome):
        """Passa subito a un bioma gia' preparato da un altro gestore con lo
        stesso `seed` (menu e partite): stesse surface, niente build."""
        self._cache[biome.name] = biome
        self.current = biome
        self.next = None
        self._pending = None
        self._since = 0
        self._trim_cache()

    def set_fade(self, steps):
        """Durata delle dissolvenze; quella in corso tiene la sua frazione."""
        steps = max(1, steps)
        self._fade_t = self._fade_t * steps // self.fade
        self.fade = steps

    def set_scroll_scale(self, f):
        """Fattore dello scorrimento (1 normale, 0 fermo), raggiunto con gradualita'."""
        self._target_scale = max(0.0, float(f))

    # ------------------------------------------------------------------
    # Passo
    # ------------------------------------------------------------------
    def update(self):
        """Un passo di simulazione: animazioni, rotazione, dissolvenze."""
        self.tick += 1
        if self.scale != self._target_scale:
            d = self._target_scale - self.scale
            self.scale = self._target_scale if abs(d) <= SCALE_RATE else \
                self.scale + (SCALE_RATE if d > 0 else -SCALE_RATE)
        if self.next is not None:
            self._fade_t += 1
            if self._fade_t >= self.fade:
                self.current = self.next
                self.next = None
                self._since = 0
                self._trim_cache()
            return
        self._since += 1
        if self._pending is None and self.rotate:
            if self._since >= self.duration - self.lead:
                self.prebuild(self.next_name())
            if self._since >= self.duration:
                self._pending = self.next_name()
                self.prebuild(self._pending)
        if self._pending is not None and self._is_built(self._pending):
            self.next = self._get_now(self._pending)
            self._pending = None
            self._fade_t = 0

    @property
    def fade_alpha(self):
        """0..255 del bioma in arrivo durante la dissolvenza (0 senza)."""
        if self.next is None:
            return 0
        return min(255, (self._fade_t * 255) // self.fade)

    # ------------------------------------------------------------------
    # Disegno (contratto del Renderer)
    # ------------------------------------------------------------------
    def draw(self, target, scroll, offset=(0, 0), tick=None):
        last = self._last_scroll
        if last is not None and scroll >= last:
            self._scroll += (scroll - last) * self.scale
        self._last_scroll = scroll
        tick = self.tick if tick is None else tick
        sc = self._scroll
        self.current.draw(target, sc, offset, tick)
        if self.next is not None:
            buf = self._buf
            if buf is None or buf.get_size() != target.get_size():
                buf = pygame.Surface(target.get_size())
                if pygame.display.get_surface() is not None:
                    buf = buf.convert()
                self._buf = buf
            self.next.draw(buf, sc, offset, tick)
            buf.set_alpha(self.fade_alpha)
            target.blit(buf, (0, 0))
