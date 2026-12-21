"""Dati degli archetipi grafici: dimensioni di canvas e hitbox per tipo.

Modulo puro (niente pygame): lo leggono le sorgenti degli sprite
(assets_src/*), le tavole di anteprima e, in M3, la simulazione
(`src/dims.py` / `src/sim/enemies.py`) per le hitbox. La hitbox e' quella
logica, centrata sul canvas come la usa il renderer; il canvas e' solo
grafico (ali, alone, fiamme) e non entra mai nelle collisioni.

Unita': pixel logici a 640x360.

Il piano non fissava le misure degli archetipi diversi dal Drone: quelle
qui sotto sono scelte per la leggibilita' della sagoma e per una scala di
minaccia coerente (piccolo e veloce -> grande e lento). `speed` e `hp`
sono solo indicativi per M3 (il tavolo gameplay decide i valori finali).
"""

# kind -> spec. `frames`: frame di animazione a tempo (2 per tutti), con le
# varianti automatiche `:flash` e `:elite`.
ENEMIES = {
    "drone": {
        "canvas": (24, 20), "hitbox": (18, 14),
        "role": "piccolo e veloce, a sciame; muso a cuneo con visore magenta",
        "speed": "fast", "hp": 1,
    },
    "weaver": {
        "canvas": (28, 22), "hitbox": (20, 14),
        "role": "traiettoria sinuosa; ali a manta viola e doppia coda a nastro",
        "speed": "medium", "hp": 2,
    },
    "diver": {
        "canvas": (30, 16), "hitbox": (22, 8),
        "role": "picchiata a freccia verso il giocatore; sagoma lunga e sottile",
        "speed": "very fast", "hp": 1,
    },
    "charger": {
        "canvas": (34, 24), "hitbox": (24, 16),
        "role": "carica in linea retta; muso a ariete d'acciaio con punte rosse",
        "speed": "burst", "hp": 4,
    },
    "gunner": {
        "canvas": (32, 28), "hitbox": (22, 20),
        "role": "si ferma e spara; disco con torretta centrale e canna lunga",
        "speed": "slow", "hp": 5,
    },
    "bulwark": {
        "canvas": (48, 40), "hitbox": (38, 30),
        "role": "grande corazzato, assorbe colpi; piastre a strati e nucleo",
        "speed": "very slow", "hp": 16,
    },
}

# Rampa scambiata dalla variante elite (base -> elite) per archetipo.
ELITE_SWAP = {
    "drone": {"mg": "or"},
    "weaver": {"mg": "or", "vi": "rd"},
    "diver": {"mg": "or"},
    "charger": {"mg": "or"},
    "gunner": {"mg": "or"},
    "bulwark": {"mg": "or", "vi": "rd"},
}

# Asteroidi: 4 taglie x 3 forme (`asteroid_<taglia><forma>`, forma 0-2),
# 8 frame di rotazione ciascuno, variante `:flash`.
ASTEROIDS = {
    "s": {"canvas": (16, 16), "hitbox": (10, 10), "fps": 10},
    "m": {"canvas": (24, 24), "hitbox": (16, 16), "fps": 8},
    "l": {"canvas": (36, 36), "hitbox": (26, 26), "fps": 6},
    "xl": {"canvas": (52, 52), "hitbox": (38, 38), "fps": 5},
}
ASTEROID_SHAPES = 3
ASTEROID_FRAMES = 8

# Pickup: capsula 16x16, hitbox 12x12, 4 frame di pulsazione.
# tipo -> rampa del simbolo e dell'anello.
PICKUPS = {
    "weapon": {"ramp": "ye", "ring": "cy", "glyph": "W"},
    "engine": {"ramp": "gr", "ring": "cy", "glyph": "E"},
    "shield": {"ramp": "bl", "ring": "cy", "glyph": "S"},
    "bomb": {"ramp": "vi", "ring": "cy", "glyph": "B"},
    "missile": {"ramp": "or", "ring": "bl", "glyph": "M"},
}
PICKUP = {"canvas": (16, 16), "hitbox": (12, 12), "frames": 4}

MISSILE = {"canvas": (16, 8), "hitbox": (10, 4), "frames": 2}

# Esplosioni: solo grafiche (hitbox 0x0), frame scelto dal mondo o a tempo.
EXPLOSIONS = {
    "explosion_s": {"canvas": (24, 24), "frames": 8, "fps": 24},
    "explosion_m": {"canvas": (48, 48), "frames": 10, "fps": 20},
    "explosion_l": {"canvas": (96, 96), "frames": 14, "fps": 18},
}

# Nave del giocatore: hitbox fissa, canvas per tier (vedi assets_src/ship.py).
PLAYER = {"hitbox": (22, 10),
          "tiers": {1: (48, 24), 2: (50, 24), 3: (52, 26), 4: (56, 28), 5: (60, 30),
                    6: (64, 32)}}


def tier_for_weapon(level):
    """Livello dell'arma (0-5, rules v3) -> tier della nave (1-6): `ship_t<tier>`.

    Uguale a src/player.py weapon_tier: un tier per livello.
    """
    return 1 + max(0, min(5, level))
