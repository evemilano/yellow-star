"""Hitbox logiche fisse per tipo di entita' (pixel logici a 640x360).

La simulazione usa solo questi rect: le entita' non hanno immagini e il
renderer centra lo sprite sul centro del rect (il canvas dello sprite puo'
essere piu' grande della hitbox: ali, alone, fiamma). Cambiare una hitbox
cambia le regole: va incrementato RULES_VERSION (src/sim/world.py) e
rigenerato il golden.

Nomi dei `kind` = chiavi dell'atlas (assets/gfx/sprites.json) dove lo sprite
esiste; per gli altri il renderer disegna un segnaposto con la palette.
"""

# Nave del giocatore e nave AI: non cresce piu' col livello weapon
SHIP = (22, 10)

# Lo sparo parte da rect.right + MUZZLE_DX (centro del proiettile)
MUZZLE_DX = 2
# Il missile parte da rect.right + MISSILE_DX
MISSILE_DX = 5

# Proiettili e pickup
PLAYER_BULLET = (10, 4)
ENEMY_BULLET = (6, 6)
MISSILE = (14, 6)
PICKUP = (16, 16)

# Nemici per archetipo. Il set definitivo (Drone, Weaver, Diver, Charger,
# Gunner, Bulwark) arriva con M3: per ora l'archetipo dipende dallo
# shoot_type del nemico
ENEMY = {
    "drone": (18, 14),      # non spara
    "gunner": (22, 16),     # basic: colpo dritto
    "striker": (20, 12),    # fast: colpo dritto frequente
    "sniper": (22, 14),     # aimed: mira alla nave piu' vicina
    "spreader": (26, 20),   # burst: ventaglio di 3
}
ARCHETYPE_BY_SHOOT = {
    "none": "drone",
    "basic": "gunner",
    "fast": "striker",
    "aimed": "sniper",
    "burst": "spreader",
}

# Asteroidi per classe di taglia: (raggio minimo della classe, hitbox).
# Il raggio estratto allo spawn (LevelManager.asteroid_size_*) sceglie la
# classe; la hitbox e' quella della classe
ASTEROID_CLASSES = (
    ("asteroid_s", 0, (16, 16)),
    ("asteroid_m", 13, (24, 24)),
    ("asteroid_l", 18, (32, 32)),
    ("asteroid_xl", 24, (40, 40)),
)


def asteroid_class(radius):
    """(kind, hitbox) della classe di taglia per un raggio estratto."""
    kind, size = ASTEROID_CLASSES[0][0], ASTEROID_CLASSES[0][2]
    for k, r_min, s in ASTEROID_CLASSES:
        if radius >= r_min:
            kind, size = k, s
    return kind, size


def enemy_archetype(shoot_type):
    """Archetipo (kind) di un nemico dal suo shoot_type."""
    return ARCHETYPE_BY_SHOOT.get(shoot_type, "drone")
