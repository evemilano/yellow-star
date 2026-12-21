# Spike display: 640x360 + SCALED + vsync

Generato da `tools/spike_display.py` il 2026-12-21 20:58.
Tempi in ms: media / p95 / max.

## Variante `default`

| voce | valore |
|---|---|
| pygame / SDL | 2.5.6 / 2.32.10 |
| driver video | windows |
| renderer SDL | direct3d ['ACCELERATED', 'PRESENTVSYNC', 'TARGETTEXTURE'] |
| hint | {'SDL_RENDER_SCALE_QUALITY': 'nearest', 'SDL_RENDER_DRIVER': None, 'SDL_RENDER_VSYNC': None, 'SDL_WINDOWS_DPI_AWARENESS': None, 'SDL_WINDOWS_DPI_SCALING': None} |
| DPI Windows | {'awareness': 'unaware', 'window_dpi': 96, 'scale_percent': 100, 'physical_primary': [1920, 1080]} |
| desktop (get_desktop_sizes) | [[1920, 1080]] |
| SCALED + vsync | True |
| surface logica | [640, 360] |
| finestra reale | [1280, 720] |
| scala / intera | [2.0, 2.0] / True |
| logical size renderer | [640, 360] |
| FPS scena (181 frame) | 60.26 |
| draw scena | 4.98 / 7.18 / 8.18 |
| flip scena | 11.55 / 13.31 / 15.23 |
| draw senza present (120 frame) | 3.413 |
| fullscreen: finestra | [1920, 1080] |
| fullscreen: FPS / flip | 60.65 / 10.86 / 12.51 / 17.30 |
| ritorno in finestra | [1920, 1080] |
| ritorno dopo Window.size | [1280, 720] |
| ripiego: finestra / vsync | [1280, 720] / True |
| ripiego: renderer | direct3d |
| ripiego: FPS | 180.24 |
| ripiego: transform.scale | 0.67 / 0.89 / 2.01 |
| ripiego: flip | 1.29 / 1.76 / 3.13 |

Dettaglio draw: layers 2.49 / 3.94 / 4.25, sprites 0.63 / 1.16 / 1.78, additive 0.47 / 0.78 / 1.07, bloom 1.39 / 2.12 / 2.33

<details><summary>JSON</summary>

```json
{
 "label": "default",
 "pygame": "2.5.6",
 "sdl": "2.32.10",
 "video_driver": "windows",
 "desktop_sizes": [
  [
   1920,
   1080
  ]
 ],
 "scaled_vsync": true,
 "surface_size": [
  640,
  360
 ],
 "window_size": [
  1280,
  720
 ],
 "scale": [
  2.0,
  2.0
 ],
 "integer_scale": true,
 "sdl_renderer": {
  "window_id": 1,
  "renderer": "direct3d",
  "renderer_flags": [
   "ACCELERATED",
   "PRESENTVSYNC",
   "TARGETTEXTURE"
  ],
  "integer_scale_hint": true,
  "logical_size": [
   640,
   360
  ],
  "max_texture": [
   8192,
   8192
  ],
  "hints": {
   "SDL_RENDER_SCALE_QUALITY": "nearest",
   "SDL_RENDER_DRIVER": null,
   "SDL_RENDER_VSYNC": null,
   "SDL_WINDOWS_DPI_AWARENESS": null,
   "SDL_WINDOWS_DPI_SCALING": null
  }
 },
 "windows_dpi": {
  "awareness": "unaware",
  "window_dpi": 96,
  "scale_percent": 100,
  "physical_primary": [
   1920,
   1080
  ]
 },
 "scene": {
  "frames": 181,
  "seconds": 3.004,
  "fps": 60.26,
  "draw_ms": {
   "mean": 4.977,
   "p50": 4.728,
   "p95": 7.183,
   "max": 8.182
  },
  "present_ms": {
   "mean": 11.554,
   "p50": 11.677,
   "p95": 13.309,
   "max": 15.23
  }
 },
 "scene_breakdown_ms": {
  "layers": {
   "mean": 2.489,
   "p50": 2.204,
   "p95": 3.935,
   "max": 4.25
  },
  "sprites": {
   "mean": 0.626,
   "p50": 0.506,
   "p95": 1.162,
   "max": 1.777
  },
  "additive": {
   "mean": 0.474,
   "p50": 0.39,
   "p95": 0.777,
   "max": 1.067
  },
  "bloom": {
   "mean": 1.388,
   "p50": 1.193,
   "p95": 2.115,
   "max": 2.333
  }
 },
 "screenshot": "d:\\python\\Yellow-Star\\build\\spike_display.png",
 "draw_only_ms_mean": 3.413,
 "fullscreen": {
  "toggle_ret": 0,
  "window_size_fullscreen": [
   1920,
   1080
  ],
  "surface_size_fullscreen": [
   640,
   360
  ],
  "loop": {
   "frames": 61,
   "seconds": 1.006,
   "fps": 60.65,
   "draw_ms": {
    "mean": 5.534,
    "p50": 5.077,
    "p95": 7.205,
    "max": 8.185
   },
   "present_ms": {
    "mean": 10.855,
    "p50": 11.301,
    "p95": 12.507,
    "max": 17.295
   }
  },
  "sdl_renderer_fullscreen": [
   640,
   360
  ],
  "toggle_back_ret": 0,
  "window_size_after": [
   1920,
   1080
  ],
  "window_flags_after": {
   "fullscreen": false,
   "is_fullscreen": false
  },
  "surface_size_after": [
   640,
   360
  ],
  "window_size_after_fix": [
   1280,
   720
  ],
  "surface_size_after_fix": [
   640,
   360
  ]
 },
 "fallback": {
  "vsync": true,
  "window_size": [
   1280,
   720
  ],
  "sdl_renderer": "direct3d",
  "loop": {
   "frames": 541,
   "seconds": 3.002,
   "fps": 180.24,
   "draw_ms": {
    "mean": 3.546,
    "p50": 3.366,
    "p95": 4.792,
    "max": 6.112
   },
   "present_ms": {
    "mean": 1.963,
    "p50": 1.845,
    "p95": 2.661,
    "max": 3.952
   }
  },
  "scale_ms": {
   "mean": 0.666,
   "p50": 0.627,
   "p95": 0.892,
   "max": 2.007
  },
  "flip_ms": {
   "mean": 1.291,
   "p50": 1.202,
   "p95": 1.764,
   "max": 3.126
  }
 }
}
```

</details>

## Variante `permonitorv2`

| voce | valore |
|---|---|
| pygame / SDL | 2.5.6 / 2.32.10 |
| driver video | windows |
| renderer SDL | direct3d ['ACCELERATED', 'PRESENTVSYNC', 'TARGETTEXTURE'] |
| hint | {'SDL_RENDER_SCALE_QUALITY': 'nearest', 'SDL_RENDER_DRIVER': None, 'SDL_RENDER_VSYNC': None, 'SDL_WINDOWS_DPI_AWARENESS': 'permonitorv2', 'SDL_WINDOWS_DPI_SCALING': None} |
| DPI Windows | {'awareness': 'per-monitor', 'window_dpi': 96, 'scale_percent': 100, 'physical_primary': [1920, 1080]} |
| desktop (get_desktop_sizes) | [[1920, 1080]] |
| SCALED + vsync | True |
| surface logica | [640, 360] |
| finestra reale | [1280, 720] |
| scala / intera | [2.0, 2.0] / True |
| logical size renderer | [640, 360] |
| FPS scena (181 frame) | 60.2 |
| draw scena | 4.29 / 5.52 / 5.97 |
| flip scena | 12.26 / 13.16 / 13.55 |
| draw senza present (120 frame) | 3.435 |
| fullscreen: finestra | [1920, 1080] |
| fullscreen: FPS / flip | 61.49 / 11.15 / 12.60 / 13.73 |
| ritorno in finestra | [1920, 1080] |
| ritorno dopo Window.size | [1280, 720] |
| ripiego: finestra / vsync | [1280, 720] / True |
| ripiego: renderer | direct3d |
| ripiego: FPS | 179.84 |
| ripiego: transform.scale | 0.68 / 1.09 / 1.55 |
| ripiego: flip | 1.29 / 1.87 / 2.82 |

Dettaglio draw: layers 2.29 / 3.49 / 3.75, sprites 0.50 / 1.01 / 1.24, additive 0.38 / 0.62 / 0.99, bloom 1.12 / 1.19 / 1.91

<details><summary>JSON</summary>

```json
{
 "label": "permonitorv2",
 "pygame": "2.5.6",
 "sdl": "2.32.10",
 "video_driver": "windows",
 "desktop_sizes": [
  [
   1920,
   1080
  ]
 ],
 "scaled_vsync": true,
 "surface_size": [
  640,
  360
 ],
 "window_size": [
  1280,
  720
 ],
 "scale": [
  2.0,
  2.0
 ],
 "integer_scale": true,
 "sdl_renderer": {
  "window_id": 1,
  "renderer": "direct3d",
  "renderer_flags": [
   "ACCELERATED",
   "PRESENTVSYNC",
   "TARGETTEXTURE"
  ],
  "integer_scale_hint": true,
  "logical_size": [
   640,
   360
  ],
  "max_texture": [
   8192,
   8192
  ],
  "hints": {
   "SDL_RENDER_SCALE_QUALITY": "nearest",
   "SDL_RENDER_DRIVER": null,
   "SDL_RENDER_VSYNC": null,
   "SDL_WINDOWS_DPI_AWARENESS": "permonitorv2",
   "SDL_WINDOWS_DPI_SCALING": null
  }
 },
 "windows_dpi": {
  "awareness": "per-monitor",
  "window_dpi": 96,
  "scale_percent": 100,
  "physical_primary": [
   1920,
   1080
  ]
 },
 "scene": {
  "frames": 181,
  "seconds": 3.007,
  "fps": 60.2,
  "draw_ms": {
   "mean": 4.294,
   "p50": 3.891,
   "p95": 5.523,
   "max": 5.973
  },
  "present_ms": {
   "mean": 12.258,
   "p50": 12.643,
   "p95": 13.159,
   "max": 13.553
  }
 },
 "scene_breakdown_ms": {
  "layers": {
   "mean": 2.293,
   "p50": 2.026,
   "p95": 3.487,
   "max": 3.754
  },
  "sprites": {
   "mean": 0.501,
   "p50": 0.395,
   "p95": 1.012,
   "max": 1.241
  },
  "additive": {
   "mean": 0.382,
   "p50": 0.344,
   "p95": 0.623,
   "max": 0.992
  },
  "bloom": {
   "mean": 1.119,
   "p50": 1.1,
   "p95": 1.192,
   "max": 1.912
  }
 },
 "screenshot": "d:\\python\\Yellow-Star\\build\\spike_display.png",
 "draw_only_ms_mean": 3.435,
 "fullscreen": {
  "toggle_ret": 0,
  "window_size_fullscreen": [
   1920,
   1080
  ],
  "surface_size_fullscreen": [
   640,
   360
  ],
  "loop": {
   "frames": 62,
   "seconds": 1.008,
   "fps": 61.49,
   "draw_ms": {
    "mean": 5.024,
    "p50": 4.575,
    "p95": 6.309,
    "max": 7.589
   },
   "present_ms": {
    "mean": 11.152,
    "p50": 12.03,
    "p95": 12.603,
    "max": 13.726
   }
  },
  "sdl_renderer_fullscreen": [
   640,
   360
  ],
  "toggle_back_ret": 0,
  "window_size_after": [
   1920,
   1080
  ],
  "window_flags_after": {
   "fullscreen": false,
   "is_fullscreen": false
  },
  "surface_size_after": [
   640,
   360
  ],
  "window_size_after_fix": [
   1280,
   720
  ],
  "surface_size_after_fix": [
   640,
   360
  ]
 },
 "fallback": {
  "vsync": true,
  "window_size": [
   1280,
   720
  ],
  "sdl_renderer": "direct3d",
  "loop": {
   "frames": 540,
   "seconds": 3.003,
   "fps": 179.84,
   "draw_ms": {
    "mean": 3.545,
    "p50": 3.351,
    "p95": 4.707,
    "max": 6.235
   },
   "present_ms": {
    "mean": 1.974,
    "p50": 1.831,
    "p95": 2.945,
    "max": 3.87
   }
  },
  "scale_ms": {
   "mean": 0.678,
   "p50": 0.617,
   "p95": 1.09,
   "max": 1.549
  },
  "flip_ms": {
   "mean": 1.291,
   "p50": 1.194,
   "p95": 1.872,
   "max": 2.822
  }
 }
}
```

</details>

## Variante `dummy`

| voce | valore |
|---|---|
| pygame / SDL | 2.5.6 / 2.32.10 |
| driver video | dummy |
| renderer SDL | software ['SOFTWARE', 'PRESENTVSYNC', 'TARGETTEXTURE'] |
| hint | {'SDL_RENDER_SCALE_QUALITY': 'nearest', 'SDL_RENDER_DRIVER': None, 'SDL_RENDER_VSYNC': None, 'SDL_WINDOWS_DPI_AWARENESS': None, 'SDL_WINDOWS_DPI_SCALING': None} |
| DPI Windows | {'awareness': 'unaware', 'physical_primary': [1920, 1080]} |
| desktop (get_desktop_sizes) | [[1024, 768]] |
| SCALED + vsync | True |
| surface logica | [640, 360] |
| finestra reale | [640, 360] |
| scala / intera | [1.0, 1.0] / True |
| logical size renderer | [640, 360] |
| FPS scena (917 frame) | 305.53 |
| draw scena | 2.92 / 4.14 / 5.86 |
| flip scena | 0.33 / 0.49 / 1.42 |
| draw senza present (120 frame) | 2.907 |
| fullscreen: finestra | That operation is not supported |
| fullscreen: FPS / flip | None / - |
| ritorno in finestra | None |
| ritorno dopo Window.size | - |
| ripiego: finestra / vsync | [1280, 720] / True |
| ripiego: renderer | software |
| ripiego: FPS | 196.73 |
| ripiego: transform.scale | 0.68 / 1.12 / 1.50 |
| ripiego: flip | 1.39 / 2.01 / 3.48 |

Dettaglio draw: layers 0.96 / 1.38 / 2.93, sprites 0.41 / 0.65 / 1.10, additive 0.37 / 0.59 / 1.17, bloom 1.19 / 1.73 / 2.93

<details><summary>JSON</summary>

```json
{
 "label": "dummy",
 "pygame": "2.5.6",
 "sdl": "2.32.10",
 "video_driver": "dummy",
 "desktop_sizes": [
  [
   1024,
   768
  ]
 ],
 "scaled_vsync": true,
 "surface_size": [
  640,
  360
 ],
 "window_size": [
  640,
  360
 ],
 "scale": [
  1.0,
  1.0
 ],
 "integer_scale": true,
 "sdl_renderer": {
  "window_id": 1,
  "renderer": "software",
  "renderer_flags": [
   "SOFTWARE",
   "PRESENTVSYNC",
   "TARGETTEXTURE"
  ],
  "integer_scale_hint": true,
  "logical_size": [
   640,
   360
  ],
  "max_texture": [
   0,
   0
  ],
  "hints": {
   "SDL_RENDER_SCALE_QUALITY": "nearest",
   "SDL_RENDER_DRIVER": null,
   "SDL_RENDER_VSYNC": null,
   "SDL_WINDOWS_DPI_AWARENESS": null,
   "SDL_WINDOWS_DPI_SCALING": null
  }
 },
 "windows_dpi": {
  "awareness": "unaware",
  "physical_primary": [
   1920,
   1080
  ]
 },
 "scene": {
  "frames": 917,
  "seconds": 3.001,
  "fps": 305.53,
  "draw_ms": {
   "mean": 2.92,
   "p50": 2.715,
   "p95": 4.144,
   "max": 5.861
  },
  "present_ms": {
   "mean": 0.325,
   "p50": 0.282,
   "p95": 0.491,
   "max": 1.423
  }
 },
 "scene_breakdown_ms": {
  "layers": {
   "mean": 0.958,
   "p50": 0.869,
   "p95": 1.379,
   "max": 2.932
  },
  "sprites": {
   "mean": 0.405,
   "p50": 0.364,
   "p95": 0.653,
   "max": 1.096
  },
  "additive": {
   "mean": 0.372,
   "p50": 0.332,
   "p95": 0.588,
   "max": 1.168
  },
  "bloom": {
   "mean": 1.185,
   "p50": 1.104,
   "p95": 1.734,
   "max": 2.929
  }
 },
 "draw_only_ms_mean": 2.907,
 "fullscreen": {
  "error": "That operation is not supported"
 },
 "fallback": {
  "vsync": true,
  "window_size": [
   1280,
   720
  ],
  "sdl_renderer": "software",
  "loop": {
   "frames": 591,
   "seconds": 3.004,
   "fps": 196.73,
   "draw_ms": {
    "mean": 2.975,
    "p50": 2.744,
    "p95": 4.288,
    "max": 6.178
   },
   "present_ms": {
    "mean": 2.078,
    "p50": 1.87,
    "p95": 3.109,
    "max": 4.487
   }
  },
  "scale_ms": {
   "mean": 0.684,
   "p50": 0.618,
   "p95": 1.119,
   "max": 1.505
  },
  "flip_ms": {
   "mean": 1.39,
   "p50": 1.235,
   "p95": 2.008,
   "max": 3.483
  }
 }
}
```

</details>

## Conclusioni (scritte a mano dopo la run del 2026-12-21)

- **SCALED + vsync=1 funziona** sul display reale: driver `windows`, renderer `direct3d` accelerato con PRESENTVSYNC, scala nearest. Monitor 1920x1080 al 100%: finestra 1280x720, scala **x2 intera** scelta da SDL; in fullscreen 1920x1080 = **x3 intera**, logical size del renderer sempre 640x360. FPS stabili a ~60 sia in finestra sia in fullscreen.
- **DPI**: `SDL_WINDOWS_DPI_AWARENESS=permonitorv2` cambia la consapevolezza del processo (unaware -> per-monitor) ma su questo monitor al 100% i risultati sono identici. Va ripetuto su un portatile al 125/150%: da unaware Windows riporta un desktop ridotto (es. 1536x864 a 125%) e SDL sceglierebbe una scala diversa con lo stretching del DWM sopra. Raccomandazione: impostare `permonitorv2` prima di `pygame.init()` in `main.py`.
- **Bug da gestire**: dopo `toggle_fullscreen()` e ritorno, la finestra resta a 1920x1080 (non fullscreen ma grande quanto il desktop). Si ripristina con `pygame._sdl2.video.Window.from_display_module().size = (1280, 720)` (+ `position = WINDOWPOS_CENTERED`): verificato, torna 1280x720. F11 dovrà salvare la dimensione prima del toggle e riapplicarla.
- **Costo del draw**: la scena di stress (5 layer a tutto schermo con alpha, 300 sprite, 300 additivi, bloom 160x90) costa ~2.7-3.4 ms a CPU calda e ~4.2-5.0 ms in media nel loop vsync (p95 5.5-7 ms): con l'attesa del vsync la CPU scende di frequenza e lo stesso lavoro dura ~50% in più. Il budget "draw sotto i 4 ms" va misurato nel loop reale, non a freddo. La voce più cara sono i layer alpha a tutto schermo (~2.2 ms per 10 blit 640x360): nei biomi definitivi i layer lontani vanno resi opachi (`convert()`, colorkey) o ritagliati alla sola fascia occupata. Il bloom a 1/4 costa ~1.1 ms.
- **flip** con SCALED+vsync è l'attesa del vsync (~11-12 ms), non costo reale.
- **Ripiego manuale** (set_mode 1280x720 + `transform.scale` dalla surface logica): `transform.scale` ~0.65 ms, flip ~1.3 ms, ma `vsync=1` senza SCALED **viene ignorato** (180+ FPS, nessuna sincronizzazione): servirebbe `clock.tick` e ci sarebbe tearing. Il ripiego è praticabile solo come piano B; SCALED resta la scelta.
- **Driver dummy**: SCALED accettato con renderer `software` (warning "no fast renderer available"), toggle_fullscreen non supportato (`pygame.error`): il codice di gioco deve tollerarlo in headless.
- Screenshot `build/spike_display.png` controllato: scena 640x360 corretta (layer, sprite, glow additivi e alone del bloom).
