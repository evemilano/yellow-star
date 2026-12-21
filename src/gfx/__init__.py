"""Grafica runtime di Yellow Star (solo pygame-ce).

- `atlas`: atlas degli sprite costruito da tools/build_assets.py;
- `bitmap_font`: font bitmap 5x7 e display 8x8 dall'atlas;
- `bloom`: bloom a 1/4 di risoluzione sulla pagina emissiva;
- `fx`: particelle, shake e flash con un RNG proprio;
- `city`: bioma City neon a 5 layer;
- `renderer`: disegna uno stato del mondo descritto da liste.
"""

LOGICAL_SIZE = (640, 360)
