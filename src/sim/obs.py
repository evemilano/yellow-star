"""Vettore di osservazione delle reti (build_observation, OBS_VERSION 5).

Unica fonte del vettore: lo usano GameEnv, World.observation (nave AI in
coop, demo) e il replay delle sessioni umane (HumanRecorder). `src/game_env.py`
riesporta questi nomi. Il layout e' nella docstring di build_observation.
"""

import math

from settings import SCREEN_WIDTH, SCREEN_HEIGHT, LIVES_CAP, MISSILE_CAP, MISSILE_DAMAGE
from src.missile import MissilePowerUp
from src.upgrades import MAX_UPGRADE_LEVEL, BOMB_CAPACITY
from src.sim.enemies import CHARGE_SPEED_CAP, DIVER_VY, GUNNER_LEAVE_SPEED

# Versione del layout di build_observation: cambia quando cambiano numero,
# ordine o significato dei valori. Genomi e checkpoint di un'altra versione
# non sono utilizzabili (vedi NeatTrainer e Game._load_ai_genome); le
# sessioni umane v4 non salvano osservazioni e restano valide.
# 1: 52 valori (oggetti piu' vicini per tipo); 2: 28 valori a 1280x740
# (corsie a distanza); 3 (M2): il layout v2 sul mondo a 640x360; 4 (M4,
# corsie a tempo d'impatto): 36 valori, corsie bersaglio, valore di un
# missile, minaccia sullo schermo, telegraph mirati alla nave; 5: 40 valori,
# in piu' la nave alleata (presente, dx, dy, piu' vicina al potenziamento);
# missile_value e screen_threat non saturano piu' (n / (n + costante): la v4
# li tagliava a 1 nel 91% e nel 45% dei passi di una buona partita)
OBS_VERSION = 5
OBS_SIZE = 40

# Corsie: fasce orizzontali alte LANE_HEIGHT px logici centrate sulla nave
# (corsia 0) e sopra/sotto (-3..+3)
LANE_HEIGHT = 20
LANE_COUNT = 7
# Orizzonte del tempo d'impatto (passi): una minaccia che arriva tra
# IMPACT_HORIZON passi o piu' vale 0, una gia' sovrapposta 1. 90 passi =
# 1.5 s: piu' del tempo minimo di reazione garantito (0.5 s, SPEED_CAP) e
# del tempo per spostarsi di due corsie alla velocita' base (40 px a 3 px/passo)
IMPACT_HORIZON = 90
# Velocita' di avvicinamento minima (px/passo) di nemici e asteroidi: un
# corpo fermo davanti alla nave (Gunner in sosta, Charger che mira) pesa
# solo quando e' vicino (45 px a 1.5 s). I proiettili nemici non hanno
# minimo: uno che si allontana non conta
MIN_CLOSING = 0.5
# Distanza a cui la corsia bersaglio scende a 0 (tutta la larghezza)
TARGET_RANGE = SCREEN_WIDTH
# Velocita' di avvicinamento massima di un nemico (carica del Charger): oltre
# IMPACT_HORIZON x CLOSING_CAP px un nemico non puo' arrivare entro l'orizzonte
CLOSING_CAP = CHARGE_SPEED_CAP
# Rank normalizzato sul soft cap del director (oltre resta 1)
RANK_OBS_CAP = 30
# Saturazione dolce n / (n + costante): valgono 0.5 con MISSILE_DAMAGE punti
# vita davanti alla nave e con SCREEN_THREAT_HALF minacce sullo schermo
# (nemici + proiettili nemici + asteroidi)
SCREEN_THREAT_HALF = 15
# Telegraph: un Gunner minaccia la nave se mira entro TELEGRAPH_AIM_DIST px
# dal suo centro; un Charger se la sua quota e' entro meta' delle due altezze
# piu' TELEGRAPH_LANE_MARGIN px
TELEGRAPH_AIM_DIST = 24
TELEGRAPH_LANE_MARGIN = 4

# Indici notevoli (threshold_policy, test, strumenti)
IDX_LANES = 12          # 12..18, corsia della nave = 15
IDX_TARGETS = 19        # 19..25, corsia della nave = 22
IDX_ENEMY = 26
IDX_POWERUP = 28
IDX_MISSILE_PICKUP = 31
IDX_MISSILE_VALUE = 33
IDX_SCREEN_THREAT = 34
IDX_TELEGRAPH = 35
IDX_ALLY = 36           # presente, dx, dy
IDX_ALLY_CLOSER = 39

# Compatibilita' (nomi della v3 letti da test e strumenti)
LANE_RANGE = SCREEN_WIDTH / 2
LEVEL_OBS_CAP = RANK_OBS_CAP

_HALF = LANE_COUNT // 2
_BOMB_MAX = max(BOMB_CAPACITY)
_INV_W = 1.0 / SCREEN_WIDTH
_INV_H = 1.0 / SCREEN_HEIGHT
_INV_HORIZON = 1.0 / IMPACT_HORIZON
_TELEGRAPH_D2 = TELEGRAPH_AIM_DIST * TELEGRAPH_AIM_DIST
_ZEROS = [0.0] * LANE_COUNT


def _nearest_n(sprites, px, py, n):
    """Gli n sprite piu' vicini a (px, py), in ordine di distanza."""
    items = list(sprites)
    items.sort(key=lambda s: (s.rect.centerx - px) ** 2 + (s.rect.centery - py) ** 2)
    return items[:n]


def _vel_straight(e):
    return -e.speed, 0.0


def _vel_charger(e):
    state = e.state
    if state == 'charge':
        return -e.charge_speed, 0.0
    return (-e.speed, 0.0) if state == 'enter' else (0.0, 0.0)


def _vel_gunner(e):
    state = e.state
    if state == 'hold':
        return 0.0, 0.0
    return (-e.speed, 0.0) if state == 'enter' else (-GUNNER_LEAVE_SPEED, 0.0)


def _vel_diver(e):
    return -e.speed, DIVER_VY * e.side


def _vel_other(e):
    vx = getattr(e, 'vx', None)
    if vx is not None:
        return vx, getattr(e, 'vy', 0.0)
    return -getattr(e, 'speed', 1.0), 0.0


_VELOCITY = {'drone': _vel_straight, 'weaver': _vel_straight, 'bulwark': _vel_straight,
             'charger': _vel_charger, 'gunner': _vel_gunner, 'diver': _vel_diver}


def _enemy_velocity(e):
    """Velocita' (vx, vy) in px per passo di un nemico, dal suo stato.

    I nemici non tengono una velocita' esplicita: la si ricava da archetipo e
    stato (src/sim/enemies.py; Weaver e Charger in avvicinamento hanno anche
    un moto verticale lento, trascurato). Un nemico di un altro tipo (boss
    della campagna) usa `vx`/`vy` se li ha, altrimenti -speed in orizzontale.
    """
    return _VELOCITY.get(e.kind, _vel_other)(e)


def _mark(danger, rect, vx, vy, s_left, s_right, lo_band, min_closing):
    """Segna in `danger` l'impatto di una minaccia (vedi _lane_danger)."""
    if rect.right < s_left:
        return
    gap = rect.left - s_right
    if gap <= 0:
        value = 1.0
        top = rect.top
        bottom = rect.bottom
    else:
        closing = -vx
        if closing < min_closing:
            if min_closing <= 0.0:
                return
            closing = min_closing
        t = gap / closing
        if t >= IMPACT_HORIZON:
            return
        value = 1.0 - t * _INV_HORIZON
        dy = vy * t
        top = rect.top + dy
        bottom = rect.bottom + dy
    rel_top = top - lo_band
    rel_bottom = bottom - lo_band
    span = LANE_COUNT * LANE_HEIGHT
    if rel_bottom <= 0 or rel_top >= span:
        return
    k0 = int(rel_top // LANE_HEIGHT) if rel_top > 0 else 0
    k1 = min(LANE_COUNT - 1, int(math.ceil(rel_bottom / LANE_HEIGHT)) - 1)
    for k in range(k0, k1 + 1):
        if value > danger[k]:
            danger[k] = value


def _lane_danger(player_rect, threats):
    """Urgenza (0-1) dell'impatto piu' vicino nel tempo in ogni corsia.

    `threats`: tuple (rect, vx, vy, min_closing). Per ogni corsia k in
    -3..+3 (fascia [cy + (k - 0.5) * LANE_HEIGHT, cy + (k + 0.5) * LANE_HEIGHT])
    vale 1 - t / IMPACT_HORIZON della minaccia che arriva prima e che, in
    quel momento, interseca la fascia: t = passi prima che il bordo sinistro
    della minaccia raggiunga il bordo destro della nave, alla velocita' di
    avvicinamento -vx (almeno `min_closing`), quota proiettata con vy. 1 se
    e' gia' sovrapposta in orizzontale; non contano le minacce passate dietro
    la nave, quelle che si allontanano e quelle oltre l'orizzonte. Le corsie
    fuori dallo schermo valgono 1 (bloccate).
    """
    cy = player_rect.centery
    s_left, s_right = player_rect.left, player_rect.right
    lo_band = cy - (_HALF + 0.5) * LANE_HEIGHT
    danger = list(_ZEROS)
    for k in range(LANE_COUNT):
        top = lo_band + k * LANE_HEIGHT
        if top >= SCREEN_HEIGHT or top + LANE_HEIGHT <= 0:
            danger[k] = 1.0
    for rect, vx, vy, min_closing in threats:
        _mark(danger, rect, vx, vy, s_left, s_right, lo_band, min_closing)
    return danger


def build_observation(player, enemies, asteroids, enemy_bullets, powerups,
                      level_manager, now_ms, ally=None):
    """Estrae OBS_SIZE (40) valori normalizzati dallo stato di gioco.

    Funzione standalone usata da GameEnv, dal replay delle sessioni umane e
    dalla nave AI in coop (World.observation): e' l'unica fonte del vettore.
    Legge solo lo stato pubblico delle entita' (non lo modifica).

    Args:
        player: Player con rect, lives, shield_hp, upgrades, missiles, bombs,
            last_shot, invincible
        enemies, asteroids, enemy_bullets, powerups: gruppi di sprite
        level_manager: il director del World (.level = rank dell'Endless)
        now_ms: tempo corrente in millisecondi (tempo virtuale del World)
        ally: Player dell'altra nave in gioco (coop), None da soli

    Posizioni e distanze normalizzate sulle dimensioni logiche (640x360),
    dx/dy relativi al centro della nave. Layout (OBS_VERSION 5):

      [0..11]  nave: x, y, vite/LIVES_CAP (5), scudo/massimo, invincibile
               (0/1), missili/MISSILE_CAP (5), bombe/2, rank/30, cooldown
               dello sparo (1 = appena sparato, 0 = pronto), livelli di
               arma, motore e scudo /5
      [12..18] pericolo nelle 7 corsie alte 20 px, dall'alto (-3) al basso
               (+3), corsia della nave al centro (15): 1 - tempo
               d'impatto / 1.5 s della prima minaccia (nemici, asteroidi,
               proiettili nemici) che arriva nella corsia, con la quota
               proiettata al momento dell'impatto (proiettili mirati, Diver,
               asteroidi in deriva); 1 se gia' sovrapposta in orizzontale o
               se la corsia e' fuori schermo (_lane_danger)
      [19..25] corsie bersaglio, stesse fasce (nave = 22): 1 - distanza /
               640 del nemico piu' vicino davanti nella corsia, cioe' dove un
               colpo dritto lo prenderebbe; 0 se nessuno
      [26..27] nemico piu' vicino: dx, dy (0, 0 se nessuno)
      [28..30] potenziamento piu' vicino (arma/motore/scudo/bomba):
               presente (0/1), dx, dy
      [31..32] pickup missili piu' vicino: dx, dy (0, 0 se nessuno)
      [33]     missile_value: hp / (hp + 5), con hp = HP dei nemici sullo
               schermo davanti alla nave e 5 = danno di un missile: quanto
               renderebbe un missile adesso
      [34]     screen_threat: n / (n + 15), con n = nemici + proiettili
               nemici + asteroidi sullo schermo: quanto renderebbe una bomba
      [35]     telegraph: 0 se nessun telegraph in corso minaccia la nave,
               altrimenti 0.5 + 0.5 x avanzamento del piu' avanzato (1 =
               sta per sparare o caricare): Gunner che mirano entro 24 px
               dal centro della nave, Charger allineati alla sua quota
      [36..38] nave alleata (coop): presente (0/1), dx, dy; tutti 0 da soli
               o se e' stata eliminata
      [39]     1 se l'alleata e' piu' vicina della nave al potenziamento di
               [28..30] (lasciarglielo), altrimenti 0

    Rispetto alla v3 (28 valori): le corsie misurano il tempo d'impatto e
    non la distanza (un proiettile veloce lontano e un asteroide lento vicino
    valevano uguale, i corpi fermi bloccavano la corsia per sempre e i colpi
    mirati non comparivano nella corsia dove sarebbero arrivati), le corsie
    bersaglio dicono dove allinearsi per colpire, e missile_value,
    screen_threat e telegraph danno alla rete i segnali per missili, bombe e
    colpi telegrafati; il secondo nemico piu' vicino non c'e' piu'.
    """
    rect = player.rect
    px, py = rect.center
    s_left = rect.left
    s_right = rect.right
    upgrades = player.upgrades
    levels = upgrades.levels

    shield_max = upgrades.shield_max
    cooldown = 1.0 - (now_ms - player.last_shot) / upgrades.shoot_delay
    rank = level_manager.level
    obs = [
        px * _INV_W,
        py * _INV_H,
        min(player.lives, LIVES_CAP) / LIVES_CAP,
        player.shield_hp / shield_max if shield_max > 0 else 0.0,
        1.0 if player.invincible else 0.0,
        min(player.missiles, MISSILE_CAP) / MISSILE_CAP,
        min(player.bombs, _BOMB_MAX) / _BOMB_MAX,
        (rank if rank < RANK_OBS_CAP else RANK_OBS_CAP) / RANK_OBS_CAP,
        cooldown if cooldown > 0.0 else 0.0,
        levels["weapon"] / MAX_UPGRADE_LEVEL,
        levels["engine"] / MAX_UPGRADE_LEVEL,
        levels["shield"] / MAX_UPGRADE_LEVEL,
    ]

    # Fasce delle corsie
    lo_band = py - (_HALF + 0.5) * LANE_HEIGHT
    danger = list(_ZEROS)
    for k in range(LANE_COUNT):
        top = lo_band + k * LANE_HEIGHT
        if top >= SCREEN_HEIGHT or top + LANE_HEIGHT <= 0:
            danger[k] = 1.0
    targets = list(_ZEROS)
    span = LANE_COUNT * LANE_HEIGHT

    on_screen = 0
    hp_ahead = 0
    telegraph = 0.0
    nearest_e = None
    nearest_d = 0
    horizon = IMPACT_HORIZON
    reach = horizon * CLOSING_CAP
    velocity = _VELOCITY
    for e in getattr(enemies, 'spritedict', enemies):
        er = e.rect
        left = er.left
        right = er.right
        top = er.top
        bottom = er.bottom
        dx = ((left + right) >> 1) - px
        dy = ((top + bottom) >> 1) - py
        d = dx * dx + dy * dy
        if nearest_e is None or d < nearest_d:
            nearest_e, nearest_d = e, d
        if right > 0 and left < SCREEN_WIDTH:
            on_screen += 1
            if dx > 0:
                hp_ahead += getattr(e, 'hp', 1)
        if right >= s_left:
            gap = left - s_right
            # Pericolo (filtro rapido: oltre l'orizzonte anche alla
            # velocita' massima di un nemico)
            if gap < reach:
                if gap <= 0:
                    value = 1.0
                    rel_top = top - lo_band
                    rel_bottom = bottom - lo_band
                else:
                    vx, vy = velocity.get(e.kind, _vel_other)(e)
                    closing = -vx
                    if closing < MIN_CLOSING:
                        closing = MIN_CLOSING
                    t = gap / closing
                    if t < horizon:
                        value = 1.0 - t * _INV_HORIZON
                        shift = vy * t - lo_band
                        rel_top = top + shift
                        rel_bottom = bottom + shift
                    else:
                        value = 0.0
                if value > 0.0 and rel_bottom > 0 and rel_top < span:
                    k0 = int(rel_top // LANE_HEIGHT) if rel_top > 0 else 0
                    k1 = -int(-rel_bottom // LANE_HEIGHT) - 1
                    if k1 >= LANE_COUNT:
                        k1 = LANE_COUNT - 1
                    for k in range(k0, k1 + 1):
                        if value > danger[k]:
                            danger[k] = value
            # Corsia bersaglio: nemico davanti (anche appena fuori dal bordo
            # destro), alla quota attuale
            if gap > 0:
                rel_top = top - lo_band
                rel_bottom = bottom - lo_band
                if rel_bottom > 0 and rel_top < span:
                    value = 1.0 - gap / TARGET_RANGE
                    if value > 0.0:
                        k0 = int(rel_top // LANE_HEIGHT) if rel_top > 0 else 0
                        k1 = -int(-rel_bottom // LANE_HEIGHT) - 1
                        if k1 >= LANE_COUNT:
                            k1 = LANE_COUNT - 1
                        for k in range(k0, k1 + 1):
                            if value > targets[k]:
                                targets[k] = value
        # Telegraph in corso verso la nave
        # (getattr: un nemico di un altro tipo, come un boss della campagna,
        # puo' avere telegraph_until senza age o aim_point)
        until = getattr(e, 'telegraph_until', -1)
        if until >= 0 and getattr(e, 'age', until) < until:
            threatened = False
            if e.kind == 'charger':
                threatened = abs(dy) <= (bottom - top + rect.height) / 2 + TELEGRAPH_LANE_MARGIN
            else:
                aim = getattr(e, 'aim_point', None)
                if aim is not None:
                    ax = aim[0] - px
                    ay = aim[1] - py
                    threatened = ax * ax + ay * ay <= _TELEGRAPH_D2
            if threatened:
                total = e.telegraph or 1
                value = 0.5 + 0.5 * (1.0 - (until - e.age) / total)
                if value > telegraph:
                    telegraph = value

    for a in getattr(asteroids, 'spritedict', asteroids):
        ar = a.rect
        right = ar.right
        if right > 0 and ar.left < SCREEN_WIDTH:
            on_screen += 1
        if right >= s_left:
            gap = ar.left - s_right
            if gap <= 0 or gap < horizon * max(-a.vx, MIN_CLOSING):
                _mark(danger, ar, a.vx, a.vy, s_left, s_right, lo_band, MIN_CLOSING)

    for b in getattr(enemy_bullets, 'spritedict', enemy_bullets):
        on_screen += 1
        br = b.rect
        if br.right >= s_left:
            gap = br.left - s_right
            if gap <= 0 or gap < -horizon * b.vx:
                _mark(danger, br, b.vx, b.vy, s_left, s_right, lo_band, 0.0)

    obs.extend(danger)
    obs.extend(targets)

    if nearest_e is not None:
        er = nearest_e.rect
        obs.append((er.centerx - px) * _INV_W)
        obs.append((er.centery - py) * _INV_H)
    else:
        obs.extend((0.0, 0.0))

    best_u = best_m = None
    du = dm = 0
    for s in getattr(powerups, 'spritedict', powerups):
        sx, sy = s.rect.center
        d = (sx - px) ** 2 + (sy - py) ** 2
        if isinstance(s, MissilePowerUp):
            if best_m is None or d < dm:
                best_m, dm = s, d
        elif best_u is None or d < du:
            best_u, du = s, d
    if best_u is not None:
        sx, sy = best_u.rect.center
        obs.extend((1.0, (sx - px) * _INV_W, (sy - py) * _INV_H))
    else:
        obs.extend((0.0, 0.0, 0.0))
    if best_m is not None:
        sx, sy = best_m.rect.center
        obs.extend(((sx - px) * _INV_W, (sy - py) * _INV_H))
    else:
        obs.extend((0.0, 0.0))

    obs.append(hp_ahead / (hp_ahead + MISSILE_DAMAGE))
    obs.append(on_screen / (on_screen + SCREEN_THREAT_HALF))
    obs.append(telegraph)

    if ally is not None:
        ax, ay = ally.rect.center
        closer = 0.0
        if best_u is not None:
            sx, sy = best_u.rect.center
            if (sx - ax) ** 2 + (sy - ay) ** 2 < du:
                closer = 1.0
        obs.extend((1.0, (ax - px) * _INV_W, (ay - py) * _INV_H, closer))
    else:
        obs.extend((0.0, 0.0, 0.0, 0.0))
    return obs
