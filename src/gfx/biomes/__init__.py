"""I 7 biomi neon dello sfondo (5 layer a tile 1280x360 ciascuno).

- `mountain`: creste viola e sole a strisce synthwave;
- `sea`: oceano notturno, luna magenta col riflesso, onde animate;
- `city`: skyline neon (src/gfx/city.py, il vertical slice A1);
- `jungle`: foresta bioluminescente con spore che fluttuano;
- `desert`: tramonto synthwave, mesas e griglia retro' in prospettiva;
- `arctic`: aurora animata, iceberg e neve;
- `space`: nebulosa, stelle a parallasse e pianeti.

`make(name, seed)` crea il bioma (non costruito: chiamare `build()`, sicuro
in un thread, poi `prepare()` nel thread principale). Gli import sono pigri:
src/gfx/city.py importa src/gfx/biomes/base.py e questo pacchetto non deve
importare city a livello di modulo.
"""

import importlib

# Ordine della rotazione dell'Endless (src/parallax.py) e della campagna.
NAMES = ("city", "desert", "sea", "jungle", "mountain", "arctic", "space")

_CLASSES = {
    "mountain": ("src.gfx.biomes.mountain", "MountainBiome"),
    "sea": ("src.gfx.biomes.sea", "SeaBiome"),
    "city": ("src.gfx.city", "CityBiome"),
    "jungle": ("src.gfx.biomes.jungle", "JungleBiome"),
    "desert": ("src.gfx.biomes.desert", "DesertBiome"),
    "arctic": ("src.gfx.biomes.arctic", "ArcticBiome"),
    "space": ("src.gfx.biomes.space", "SpaceBiome"),
}

assert set(NAMES) == set(_CLASSES)


def biome_class(name):
    mod, cls = _CLASSES[name]
    return getattr(importlib.import_module(mod), cls)


def make(name, seed=0):
    """Bioma `name` non ancora costruito."""
    return biome_class(name)(seed)


def preload():
    """Importa tutti i moduli dei biomi (nel thread principale: l'import in
    un thread di prebuild prenderebbe il lock degli import a meta' frame)."""
    for name in NAMES:
        biome_class(name)
