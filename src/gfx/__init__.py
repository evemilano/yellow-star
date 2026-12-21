"""Grafica runtime di Yellow Star (solo pygame-ce).

- `atlas`: atlas degli sprite costruito da tools/build_assets.py;
- `bitmap_font`: font bitmap 5x7 e display 8x8 dall'atlas;
- `bloom`: bloom a 1/4 di risoluzione sulla pagina emissiva;
- `fx`: particelle, shake e flash con un RNG proprio;
- `biomes`: i 7 biomi neon a 5 layer (base comune in `biomes/base.py`);
- `city`: bioma City neon a 5 layer (uno dei 7);
- `renderer`: disegna uno stato del mondo descritto da liste.
"""

LOGICAL_SIZE = (640, 360)
