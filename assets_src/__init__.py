"""Sorgenti degli sprite: ASCII + legenda e generatori procedurali.

Ogni modulo espone `sprites()` -> lista di `tools.pixelkit.SpriteDef`.
tools/build_assets.py li raccoglie nell'ordine di `MODULES`.
"""

MODULES = ("ship", "enemies", "asteroids", "projectiles", "pickups", "effects", "bosses", "font",
           "logo")
