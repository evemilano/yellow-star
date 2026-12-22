"""Hitbox logiche fisse per tipo di entita' (pixel logici a 640x360).

La simulazione usa solo questi rect: le entita' non hanno immagini e il
renderer centra lo sprite sul centro del rect (il canvas dello sprite puo'
essere piu' grande della hitbox: ali, alone, fiamma). Cambiare una hitbox
cambia le regole: va incrementato RULES_VERSION (src/sim/world.py) e
rigenerato il golden.

I valori sono duplicati da `assets_src/archetypes.py` (i dati degli sprite,
che il gioco congelato non include): `tests/test_m3.py`
(`test_dims_match_archetype_data`) controlla che coincidano.

Nomi dei `kind` = chiavi dell'atlas (assets/gfx/sprites.json).
"""

# Nave del giocatore e nave AI: non cresce col livello weapon
SHIP = (22, 10)

# Lo sparo parte da rect.right + MUZZLE_DX (centro del proiettile)
MUZZLE_DX = 2
# Il missile parte da rect.right + MISSILE_DX
MISSILE_DX = 5

# Proiettili e pickup
PLAYER_BULLET = (10, 4)
ENEMY_BULLET = (6, 6)
MISSILE = (10, 4)
PICKUP = (12, 12)

# Nemici per archetipo (src/sim/enemies.py)
ENEMY = {
    "drone": (18, 14),
    "weaver": (20, 14),
    "diver": (22, 8),
    "charger": (24, 16),
    "gunner": (22, 20),
    "bulwark": (38, 30),
}

# Boss della campagna (src/sim/boss.py, M6): hitbox delle parti per kind.
# Telai `boss_<telaio>` (scafo) con le parti agganciate `_core` (punto
# debole) e `_turret` (cannoni; nel serpent i segmenti del corpo); il finale
# `boss_eclipse`. Le posizioni delle parti rispetto al centro dello scafo sono
# in src/content/bosses.py. Lo sprite (A4) e' centrato sulla hitbox come per
# i nemici; scafi e cannoni coincidono con `hitbox` e `turret.hitbox` di
# assets_src/archetypes.py `BOSSES` (test in tests/test_campaign.py).
BOSS = {
    "boss_frigate": (72, 28),
    "boss_frigate_core": (12, 12),
    "boss_frigate_turret": (12, 8),
    "boss_carrier": (96, 48),
    "boss_carrier_core": (16, 14),
    "boss_carrier_turret": (12, 10),
    "boss_serpent": (30, 20),
    "boss_serpent_core": (10, 10),
    "boss_serpent_turret": (20, 16),
    "boss_fortress": (84, 88),
    "boss_fortress_core": (20, 20),
    "boss_fortress_turret": (16, 12),
    "boss_eclipse": (72, 72),
    "boss_eclipse_core": (18, 18),
    "boss_eclipse_turret": (14, 14),
}

# Laser dei boss: altezza del raggio (la lunghezza va dal cannone al bordo
# sinistro) e del raggio in fase di avviso (solo disegno, non colpisce)
BOSS_LASER_H = 10

# Asteroidi per taglia: kind `asteroid_<taglia>` (il renderer aggiunge la
# forma 0-2). La taglia xl esiste nell'atlas ma l'Endless non la usa
ASTEROID = {
    "s": (10, 10),
    "m": (16, 16),
    "l": (26, 26),
}
