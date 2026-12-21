"""Vettore di osservazione delle reti (build_observation, OBS_VERSION 2).

Unica fonte del vettore: lo usano GameEnv, World.observation (nave AI in
coop) e HumanRecorder. `src/game_env.py` riesporta questi nomi.
"""

import heapq
from settings import SCREEN_WIDTH, SCREEN_HEIGHT, PLAYER_LIVES
from src.missile import MissilePowerUp
from src.upgrades import MAX_UPGRADE_LEVEL


def _nearest_n(sprites, px, py, n):
    """Trova gli n sprite piu' vicini a (px, py)."""
    items = sprites.sprites()
    if len(items) <= n:
        items.sort(key=lambda s: (s.rect.centerx - px) ** 2 + (s.rect.centery - py) ** 2)
        return items
    return heapq.nsmallest(
        n, items,
        key=lambda s: (s.rect.centerx - px) ** 2 + (s.rect.centery - py) ** 2
    )


# Versione del layout di build_observation: cambia quando cambiano numero,
# ordine o significato dei valori. Genomi, checkpoint e sessioni umane di
# un'altra versione non sono utilizzabili (vedi NeatTrainer e HumanRecorder).
# v3 (M2, provvisoria): stesso layout a 28 valori della v2, ma sul mondo a
# 640x360 con hitbox fisse (src/dims.py), corsie alte 20 px e velocita'
# dimezzate: le posizioni sono normalizzate sulle dimensioni logiche, ma
# distanze relative, corsie e tempi d'impatto hanno un altro significato,
# quindi i genomi v2 non sono riusabili. Il vettore v3 definitivo (36 valori)
# arriva con M4
OBS_VERSION = 3
OBS_SIZE = 28

# Sensori a corsie: fasce orizzontali alte LANE_HEIGHT px logici centrate
# sulla nave (corsia 0) e sopra/sotto (-3..+3). Nemici e asteroidi si muovono
# solo in orizzontale, quindi una minaccia in una corsia resta in quella corsia
LANE_HEIGHT = 20
LANE_COUNT = 7
LANE_RANGE = SCREEN_WIDTH / 2  # 320 px: distanza a cui la vicinanza scende a 0
LEVEL_OBS_CAP = 20


def _lane_danger(player_rect, threats):
    """Vicinanza (0-1) della minaccia piu' vicina davanti in ogni corsia.

    Per ogni corsia k in -3..+3, la fascia [cy + (k - 0.5) * LANE_HEIGHT,
    cy + (k + 0.5) * LANE_HEIGHT]: 1 - distanza / LANE_RANGE della minaccia
    (rect) che la interseca e non e' ancora passata dietro la nave
    (right >= left della nave), 1 se e' gia' sovrapposta in orizzontale.
    Le corsie fuori dallo schermo valgono 1 (bloccate).
    """
    cy = player_rect.centery
    left, right = player_rect.left, player_rect.right
    half = LANE_COUNT // 2
    bands = [(cy + (k - 0.5) * LANE_HEIGHT, cy + (k + 0.5) * LANE_HEIGHT)
             for k in range(-half, half + 1)]
    danger = [1.0 if top >= SCREEN_HEIGHT or bottom <= 0 else 0.0 for top, bottom in bands]
    lo_band, hi_band = bands[0][0], bands[-1][1]
    for r in threats:
        if r.right < left or r.bottom <= lo_band or r.top >= hi_band:
            continue
        gap = r.left - right
        prox = 1.0 if gap <= 0 else 1.0 - gap / LANE_RANGE
        if prox <= 0.0:
            continue
        for i, (top, bottom) in enumerate(bands):
            if r.bottom > top and r.top < bottom and prox > danger[i]:
                danger[i] = prox
    return danger


def build_observation(player, enemies, asteroids, enemy_bullets, powerups,
                      level_manager, now_ms):
    """Estrae OBS_SIZE (28) valori normalizzati dallo stato di gioco.

    Funzione standalone usata da GameEnv, da HumanRecorder e dalla nave AI in
    coop (World.observation): e' l'unica fonte del vettore di osservazione.

    Args:
        player: Player con rect, lives, shield_hp, upgrades, missiles, bombs, last_shot
        enemies: sprite Group di nemici
        asteroids: sprite Group di asteroidi
        enemy_bullets: sprite Group di proiettili nemici
        powerups: sprite Group di power-up (potenziamenti e missili)
        level_manager: il director del World (.level = rank dell'Endless)
        now_ms: tempo corrente in millisecondi (tempo virtuale del World)

    Posizioni normalizzate sulle dimensioni logiche (SCREEN_WIDTH x
    SCREEN_HEIGHT, 640x360). Layout (OBS_VERSION 3, uguale alla 2):
      [0..11]  nave: x, y, vite, scudo/max, invincibile, missili/3, bombe/3,
               rank/20, cooldown dello sparo, livelli arma, motore, scudo /5
               (rules v3: tracce a 5 livelli)
      [12..18] pericolo nelle 7 corsie dall'alto (-3) al basso (+3), corsia
               della nave al centro: vicinanza 0-1 di nemici, asteroidi e
               proiettili nemici davanti (_lane_danger)
      [19..22] 2 nemici piu' vicini: dx, dy
      [23..25] potenziamento (arma/motore/scudo) piu' vicino: presente, dx, dy
      [26..27] pickup missili piu' vicino: dx, dy
    Totale: 28. La versione 1 (52 valori: 3 nemici, 3 asteroidi e 3 proiettili
    per distanza, un solo power-up di qualsiasi tipo) lasciava alle reti il
    calcolo di "minaccia nella mia corsia": la popolazione restava ferma al
    bordo sinistro e non inseguiva i power-up.
    """
    rect = player.rect
    px = rect.centerx
    py = rect.centery

    shield_max = max(1, player.upgrades.shield_max)
    shoot_delay = player.upgrades.shoot_delay
    shoot_cooldown = max(0.0, 1.0 - (now_ms - player.last_shot) / shoot_delay)
    levels = player.upgrades.levels
    obs = [
        px / SCREEN_WIDTH,
        py / SCREEN_HEIGHT,
        player.lives / PLAYER_LIVES,
        player.shield_hp / shield_max,
        1.0 if player.invincible else 0.0,
        min(player.missiles, 3) / 3.0,
        min(player.bombs, 3) / 3.0,
        min(level_manager.level, LEVEL_OBS_CAP) / LEVEL_OBS_CAP,
        shoot_cooldown,
        levels["weapon"] / MAX_UPGRADE_LEVEL,
        levels["engine"] / MAX_UPGRADE_LEVEL,
        levels["shield"] / MAX_UPGRADE_LEVEL,
    ]

    threats = [s.rect for s in enemies]
    threats += [s.rect for s in asteroids]
    threats += [s.rect for s in enemy_bullets]
    obs.extend(_lane_danger(rect, threats))

    nearest_enemies = _nearest_n(enemies, px, py, 2)
    for e in nearest_enemies:
        obs.append((e.rect.centerx - px) / SCREEN_WIDTH)
        obs.append((e.rect.centery - py) / SCREEN_HEIGHT)
    obs.extend([0.0, 0.0] * (2 - len(nearest_enemies)))

    upgrades, missiles = [], []
    for s in powerups:
        (missiles if isinstance(s, MissilePowerUp) else upgrades).append(s)
    nearest = min(upgrades, key=lambda s: (s.rect.centerx - px) ** 2 + (s.rect.centery - py) ** 2,
                  default=None)
    if nearest is not None:
        obs.extend([1.0, (nearest.rect.centerx - px) / SCREEN_WIDTH,
                    (nearest.rect.centery - py) / SCREEN_HEIGHT])
    else:
        obs.extend([0.0, 0.0, 0.0])
    nearest = min(missiles, key=lambda s: (s.rect.centerx - px) ** 2 + (s.rect.centery - py) ** 2,
                  default=None)
    if nearest is not None:
        obs.extend([(nearest.rect.centerx - px) / SCREEN_WIDTH,
                    (nearest.rect.centery - py) / SCREEN_HEIGHT])
    else:
        obs.extend([0.0, 0.0])

    return obs
