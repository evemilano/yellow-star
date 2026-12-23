"""Regole definitive dell'Endless (M3, rules v3).

Archetipi (movimento, HP, fuoco, telegraph), danno unico, missile homing,
asteroidi distruttibili, pity dei drop, vite extra, difficolta', director
(rank, ondate, campi, formazioni, tetti) e soak di 10 seed x 5 minuti.
"""

import gc
import math

import pygame
import pytest

from settings import SCREEN_WIDTH, SCREEN_HEIGHT


# ---------------------------------------------------------------------------
# Utilita'
# ---------------------------------------------------------------------------

def quiet_world(difficulty="normal", listen=True, seed=1, n_ships=1):
    """World senza director: niente ondate, campi o pickup automatici."""
    from src.sim.world import World
    world = World(n_ships=n_ships, seed=seed, listen=listen, difficulty=difficulty)
    world.director.step = lambda frozen: None
    return world


def run(world, ticks, actions=None, collect=None):
    """Avanza `ticks` passi con azioni fisse; raccoglie gli eventi per tipo."""
    events = []
    acts = (actions or {},) * len(world.ships)
    for _ in range(ticks):
        world.step(acts)
        if collect is not None:
            events.extend(e for e in world.events if e[0] in collect)
        if world.done:
            break
    return events


def park_ship(world, y=SCREEN_HEIGHT - 12):
    """Nave in un angolo, fuori dalla traiettoria dei test."""
    world.ships[0].player.reset_position((40, y))


def spawn(world, kind, y=180, elite=False, x=None, side=1):
    world.spawn_enemy(kind, y, side=side, elite=elite, x=x)
    return [e for e in world.enemies if e.kind == kind][-1]


class _FixedRandom:
    """Sostituto dell'RNG del World con random() fisso (il resto delegato)."""

    def __init__(self, rng, value):
        self._rng = rng
        self.value = value

    def random(self):
        return self.value

    def __getattr__(self, name):
        return getattr(self._rng, name)


# ---------------------------------------------------------------------------
# Dati
# ---------------------------------------------------------------------------

def test_dims_match_archetype_data():
    """src/dims.py duplica le hitbox di assets_src/archetypes.py."""
    from assets_src import archetypes as A
    from src import dims
    for kind, spec in A.ENEMIES.items():
        assert dims.ENEMY[kind] == spec["hitbox"], kind
    assert set(dims.ENEMY) == set(A.ENEMIES)
    for size, hb in dims.ASTEROID.items():
        assert A.ASTEROIDS[size]["hitbox"] == hb, size
    assert dims.PICKUP == A.PICKUP["hitbox"]
    assert dims.MISSILE == A.MISSILE["hitbox"]
    assert dims.SHIP == A.PLAYER["hitbox"]


def test_archetype_table():
    from src.sim.enemies import ARCHETYPES
    hp = {k: a.hp for k, a in ARCHETYPES.items()}
    pts = {k: a.points for k, a in ARCHETYPES.items()}
    assert hp == {"drone": 1, "weaver": 1, "diver": 1, "charger": 2, "gunner": 3, "bulwark": 6}
    assert pts == {"drone": 100, "weaver": 150, "diver": 150, "charger": 200,
                   "gunner": 300, "bulwark": 500}
    assert [k for k, a in ARCHETYPES.items() if a.guaranteed_drop] == ["bulwark"]


def test_elite_modifier():
    world = quiet_world()
    normal = spawn(world, "gunner")
    elite = spawn(world, "gunner", elite=True)
    assert elite.hp == 2 * normal.hp == 6
    assert elite.fire_delay == pytest.approx(normal.fire_delay * 0.7)
    assert elite.variant == "elite" and normal.variant is None


# ---------------------------------------------------------------------------
# Archetipi
# ---------------------------------------------------------------------------

def test_drone_straight_and_silent():
    world = quiet_world()
    park_ship(world)
    d = spawn(world, "drone", y=100)
    ys, xs = set(), []
    for _ in range(200):
        world.step(({},))
        ys.add(d.rect.centery)
        xs.append(d.rect.centerx)
    assert ys == {100}
    assert xs == sorted(xs, reverse=True) and xs[0] > xs[-1]
    assert len(world.enemy_bullets) == 0


def test_weaver_sine_and_straight_shot():
    from src.sim.enemies import WEAVER_AMPLITUDE
    world = quiet_world()
    park_ship(world)
    w = spawn(world, "weaver", y=150)
    ys = []
    shots = []
    for _ in range(400):
        world.step(({},))
        if w.alive():
            ys.append(w.rect.centery)
        shots.extend(b for b in world.enemy_bullets if b not in shots)
    assert max(ys) - min(ys) >= WEAVER_AMPLITUDE * 1.5
    assert max(abs(y - 150) for y in ys) <= WEAVER_AMPLITUDE + 1
    assert shots and all(b.vy == pytest.approx(0, abs=1e-9) and b.vx < 0 for b in shots)


def test_diver_crosses_lanes_and_bounces():
    world = quiet_world()
    park_ship(world, y=12)
    d = spawn(world, "diver", y=40, side=1)
    ys = []
    for _ in range(320):
        world.step(({},))
        if not d.alive():
            break
        ys.append(d.rect.centery)
    # Attraversa almeno 10 corsie da 20 px e rimbalza sul bordo basso
    assert max(ys) - min(ys) > 200
    peak = ys.index(max(ys))
    assert 0 < peak < len(ys) - 1 and ys[-1] < max(ys)
    assert len(world.enemy_bullets) == 0


def test_charger_holds_telegraphs_and_charges_on_locked_lane():
    from src.sim.enemies import CHARGER_HOLD_X, MIN_TELEGRAPH_TICKS
    world = quiet_world()
    world.ships[0].player.reset_position((40, 260))
    c = spawn(world, "charger", y=120)
    tele = []
    xs = []
    for t in range(600):
        world.step(({},))
        for e in world.events:
            if e[0] == 'telegraph_start':
                tele.append((t, e))
        if not c.alive():
            break
        xs.append((t, c.rect.centerx, c.rect.centery, c.state))
    assert len(tele) == 1
    t0, ev = tele[0]
    assert ev[4]['kind'] == 'charger' and ev[4]['ticks'] >= MIN_TELEGRAPH_TICKS
    # Ha seguito la quota della nave (da 120 verso 260) prima del telegraph
    y_lock = ev[2]
    assert y_lock > 150
    assert ev[4]['ty'] == y_lock
    # Fermo durante il telegraph, alla quota agganciata
    during = [(x, y) for t, x, y, s in xs if t0 <= t < t0 + ev[4]['ticks'] - 1]
    assert len(set(during)) == 1 and during[0][1] == y_lock
    assert abs(during[0][0] - SCREEN_WIDTH * CHARGER_HOLD_X) <= 2
    # Poi carica in linea retta, piu' veloce dell'entrata
    charge = [(x, y) for t, x, y, s in xs if s == "charge"]
    assert len(charge) > 5 and {y for _x, y in charge} == {y_lock}
    assert charge[0][0] - charge[5][0] >= 5 * 4.5


def test_chargers_keep_their_own_lane():
    """Rules v4: Charger sulla stessa quota, o che inseguono la stessa nave,
    non si sovrappongono mai sullo schermo e caricano da corsie diverse."""
    for ship_y, ys in ((180, (180, 180, 180)), (350, (330, 350, 300)),
                       (10, (24, 24, 60)), (200, (60, 340, 200, 200))):
        world = quiet_world()
        world.ships[0].player.reset_position((40, ship_y))
        world.ships[0].player.lives = 99
        chargers = [spawn(world, "charger", y=y) for y in ys]
        locked = {}
        for t in range(900):
            # La nave attraversa lo schermo: gli inseguitori cambiano verso
            world.step(({'vertical': 1 if (t // 60) % 2 else -1},))
            alive = [c for c in chargers if c.alive()]
            for i, a in enumerate(alive):
                if a.state in ("telegraph", "charge"):
                    locked.setdefault(id(a), a.rect.centery)
                    assert a.rect.centery == locked[id(a)]
                for b in alive[:i]:
                    if max(a.rect.left, b.rect.left) < SCREEN_WIDTH - 24:
                        assert not a.rect.colliderect(b.rect), (ship_y, t, a.state, b.state)
            if not alive:
                break
        assert len(locked) == len(ys) and not any(c.alive() for c in chargers)


def test_gunner_holds_and_fires_telegraphed_aimed_shot():
    from src.sim.enemies import GUNNER_HOLD_X, GUNNER_SHOTS
    world = quiet_world()
    ship = world.ships[0].player
    ship.reset_position((60, 300))
    g = spawn(world, "gunner", y=80)
    assert g.hp == 3
    tele = []
    fired = []
    for t in range(900):
        world.step(({},))
        for e in world.events:
            if e[0] == 'telegraph_start':
                tele.append((t, e))
        for b in world.enemy_bullets:
            if all(b is not f[1] for f in fired):
                fired.append((t, b))
        if not g.alive():
            break
        if g.state == "hold":
            assert abs(g.rect.centerx - SCREEN_WIDTH * GUNNER_HOLD_X) <= 1
    assert len(tele) == GUNNER_SHOTS and len(fired) == GUNNER_SHOTS
    for (tt, ev), (tf, b) in zip(tele, fired):
        # Il colpo parte alla fine del telegraph (>= 0.5 s), verso il punto
        # mirato all'inizio
        assert tf - tt >= 30
        assert (ev[4]['tx'], ev[4]['ty']) == ship.rect.center
        ang = math.atan2(b.vy, b.vx)
        # (il colpo parte da rect.left, l'evento dal centro: tolleranza)
        _etype, ex, ey, _ship, _data = ev
        want = math.atan2(ev[4]['ty'] - ey, ev[4]['tx'] - ex)
        assert abs(ang - want) < 0.06
    assert g.state == "leave" or not g.alive()


def test_gunners_on_same_lane_do_not_stack():
    """Due Gunner sulla stessa quota si fermano affiancati, non sovrapposti."""
    from src.sim.enemies import GUNNER_HOLD_X, GUNNER_HOLD_STEP
    world = quiet_world()
    park_ship(world)
    a = spawn(world, "gunner", y=120)
    run(world, 20)
    b = spawn(world, "gunner", y=120)
    for _ in range(400):
        world.step(({},))
        if a.state == "hold" and b.state == "hold":
            break
    assert a.state == b.state == "hold"
    assert a.fx == SCREEN_WIDTH * GUNNER_HOLD_X
    assert b.fx == a.fx - GUNNER_HOLD_STEP
    assert not a.rect.colliderect(b.rect)


def test_bulwark_fan_and_guaranteed_drop():
    world = quiet_world()
    park_ship(world, y=12)
    b = spawn(world, "bulwark", y=200)
    assert b.hp == 6
    while not world.enemy_bullets:
        world.step(({},))
    assert len(world.enemy_bullets) == 3
    angles = sorted(round(math.degrees(math.atan2(e.vy, e.vx)) % 360) for e in world.enemy_bullets)
    assert angles == [165, 180, 195]
    world.rng = _FixedRandom(world.rng, 0.99)   # nessun drop casuale
    assert world.damage_enemy(b, 6, 'bullet', world.ships[0])
    assert len(world.powerups) == 1


def test_elite_gunner_and_bulwark_spread():
    world = quiet_world()
    park_ship(world, y=12)
    spawn(world, "bulwark", y=200, elite=True)
    while not world.enemy_bullets:
        world.step(({},))
    assert len(world.enemy_bullets) == 5


# ---------------------------------------------------------------------------
# Danno unico
# ---------------------------------------------------------------------------

def test_bullet_damage_hit_then_kill_events():
    world = quiet_world()
    ship = world.ships[0]
    ship.player.reset_position((300, 180))
    g = spawn(world, "gunner", y=180, x=400)
    g.state = "hold"
    g.next_fire = 10 ** 9
    events = run(world, 200, {'shoot': True}, collect=('enemy_hit', 'enemy_killed'))
    kinds = [e[0] for e in events]
    assert kinds[:3] == ['enemy_hit', 'enemy_hit', 'enemy_killed']
    assert events[0][4]['hp'] == 2 and events[1][4]['hp'] == 1
    assert events[2][4]['cause'] == 'bullet' and events[2][4]['points'] == 300
    assert ship.enemies_killed == 1 and world.score >= 300


def test_ram_half_points_no_drop():
    world = quiet_world()
    world.rng = _FixedRandom(world.rng, 0.0)   # ogni drop casuale riuscirebbe
    ship = world.ships[0]
    b = spawn(world, "bulwark", y=ship.player.rect.centery, x=ship.player.rect.right + 10)
    events = run(world, 5, collect=('enemy_killed', 'ship_hit'))
    killed = [e for e in events if e[0] == 'enemy_killed']
    assert len(killed) == 1 and killed[0][4]['cause'] == 'ram'
    assert world.score == 250 and not b.alive()
    assert len(world.powerups) == 0     # niente drop, nemmeno il garantito
    assert ship.ram_kills == 1 and ship.total_kills == 0
    assert any(e[0] == 'ship_hit' for e in events)


def test_bomb_kills_everything_and_asteroids():
    world = quiet_world()
    ship = world.ships[0]
    p = ship.player
    p.upgrades.levels['bomb'] = 1
    p.bombs = 1
    for kind in ("drone", "bulwark", "gunner"):
        spawn(world, kind, y=60, x=500)
    world.spawn_asteroid("l", 450, 300, -1.0)
    world.enemy_fire(500, 100, 180)
    events = run(world, 1, {'bomb': True}, collect=('enemy_killed', 'asteroid_destroyed', 'bomb_used'))
    assert {e[4]['cause'] for e in events if e[0] == 'enemy_killed'} == {'bomb'}
    assert sum(1 for e in events if e[0] == 'enemy_killed') == 3
    assert len(world.enemies) == 0 and len(world.asteroids) == 0 and len(world.enemy_bullets) == 0
    assert ship.bomb_kills == 3
    assert world.score == 100 + 500 + 300 + 25


def test_elite_points_double():
    world = quiet_world()
    e = spawn(world, "drone", elite=True)
    assert world.damage_enemy(e, 1, 'bullet', world.ships[0]) is False
    assert world.damage_enemy(e, 1, 'bullet', world.ships[0]) is True
    assert world.score == 200


# ---------------------------------------------------------------------------
# Missile
# ---------------------------------------------------------------------------

def test_missile_homes_with_limited_turn():
    from settings import MISSILE_TURN_DEG
    from src.missile import Missile
    world = quiet_world()
    target = spawn(world, "bulwark", y=60, x=400)
    target.speed = 0
    m = Missile(100, 300, world.enemies)
    headings = [m.heading]
    for _ in range(30):
        m.update(1.0)
        headings.append(m.heading)
    steps = [abs(b - a) for a, b in zip(headings, headings[1:])]
    assert max(steps) <= math.radians(MISSILE_TURN_DEG) + 1e-9
    # Vira verso l'alto (y decrescente: heading negativo) verso il bersaglio
    assert headings[-1] < -0.5
    assert m.rect.centery < 300


def test_missile_piercing_damage_budget():
    world = quiet_world()
    ship = world.ships[0]
    p = ship.player
    p.reset_position((40, 180))
    p.missiles = 1
    a = spawn(world, "gunner", y=180, x=200)
    b = spawn(world, "gunner", y=180, x=260)
    for e in (a, b):
        e.state = "hold"
        e.next_fire = 10 ** 9
        e.speed = 0
    run(world, 1, {'missile': True})
    assert len(ship.missiles) == 1
    events = run(world, 120, collect=('enemy_killed', 'enemy_hit'))
    # 5 punti: 3 al primo Gunner (ucciso), 2 al secondo (resta a 1 HP)
    assert not a.alive() and b.alive() and b.hp == 1
    assert len(ship.missiles) == 0
    assert [e[4]['cause'] for e in events if e[0] == 'enemy_killed'] == ['missile']
    assert ship.missile_kills == 1


def test_missile_pickup_every_10s_with_cap():
    from settings import MISSILE_CAP, MISSILE_POWERUP_INTERVAL
    from src.missile import MissilePowerUp
    from src.sim.world import World
    world = World(n_ships=1, seed=3)
    world._take_hit = lambda ship, now, source: True
    spawned = []
    for _ in range(MISSILE_POWERUP_INTERVAL * 3):
        before = {id(s) for s in world.powerups}
        world.step(({},))
        for s in world.powerups:
            if isinstance(s, MissilePowerUp) and id(s) not in before:
                spawned.append(world.tick)
    assert spawned == [MISSILE_POWERUP_INTERVAL * k for k in (1, 2, 3)]
    # Tetto: oltre MISSILE_CAP il pickup vale punti
    world = quiet_world()
    p = world.ships[0].player
    p.missiles = MISSILE_CAP
    pu = MissilePowerUp(world.rng)
    pu.rect.center = p.rect.center
    world.powerups.add(pu)
    world.step(({},))
    assert p.missiles == MISSILE_CAP and world.score > 0


# ---------------------------------------------------------------------------
# Asteroidi
# ---------------------------------------------------------------------------

def test_asteroid_hp_split_points_and_absorb():
    from settings import ASTEROID_HP, ASTEROID_POINTS
    assert ASTEROID_HP == {"s": 2, "m": 4, "l": 8}
    world = quiet_world()
    ship = world.ships[0]
    ship.player.reset_position((200, 180))
    world.spawn_asteroid("l", 320, 180, 0.0)
    big = list(world.asteroids)[0]
    events = run(world, 200, {'shoot': True}, collect=('asteroid_hit', 'asteroid_destroyed'))
    destroyed = [e for e in events if e[0] == 'asteroid_destroyed']
    assert destroyed[0][4]['kind'] == 'asteroid_l'
    assert sum(1 for e in events if e[0] == 'asteroid_hit' and e[4]['kind'] == 'asteroid_l') == 7
    assert not big.alive()
    # Due piccoli dalla divisione, poi distrutti anche loro (o in volo)
    pieces = [e for e in destroyed if e[4]['kind'] == 'asteroid_s']
    assert world.asteroids_spawned == 3
    assert world.score == ASTEROID_POINTS * len(destroyed)
    assert len(pieces) + len(world.asteroids) == 2
    # Nessun proiettile ha attraversato l'asteroide grande finche' era vivo
    assert ship.asteroids_destroyed == len(destroyed)


def test_asteroids_only_in_hazard_fields():
    from src.sim import director as D
    from src.sim.world import World
    world = World(n_ships=1, seed=11, listen=True)
    world.ships[0].player.reset_position((20, 12))
    windows = []
    seen_outside = 0
    for _ in range(D.HAZARD_FIRST_TICK + D.HAZARD_TICKS + 60):
        before = world.asteroids_spawned
        world.step(({},))
        for e in world.events:
            if e[0] == 'hazard_start':
                windows.append(world.tick)
        if world.asteroids_spawned > before and not world.director.hazard_active:
            seen_outside += 1
    assert windows == [D.HAZARD_FIRST_TICK]
    assert seen_outside == 0 and world.asteroids_spawned > 5


# ---------------------------------------------------------------------------
# Power-up, pity, vite
# ---------------------------------------------------------------------------

def test_pity_drop_after_12_dry_kills():
    from settings import POWERUP_PITY_KILLS
    world = quiet_world()
    world.rng = _FixedRandom(world.rng, 0.99)
    ship = world.ships[0]
    drops = []
    for i in range(POWERUP_PITY_KILLS * 2):
        e = spawn(world, "drone")
        world.damage_enemy(e, 1, 'bullet', ship)
        drops.append(len(world.powerups))
    assert drops[POWERUP_PITY_KILLS - 2] == 0
    assert drops[POWERUP_PITY_KILLS - 1] == 1
    assert drops[2 * POWERUP_PITY_KILLS - 1] == 2
    # Con il 10% (random < 0.10) il drop arriva subito
    world.rng = _FixedRandom(world.rng._rng, 0.05)
    world.powerups.empty()
    world.damage_enemy(spawn(world, "drone"), 1, 'bullet', ship)
    assert len(world.powerups) == 1 and world.dry_kills == 0


def test_drop_type_weighted_to_lowest_track():
    world = quiet_world()
    ship = world.ships[0]
    lv = ship.player.upgrades.levels
    lv.update(engine=5, weapon=5, shield=5, bomb=0)
    picks = [world._pick_ptype(ship) for _ in range(400)]
    assert picks.count('bomb') > 300
    lv.update(engine=0, weapon=4, shield=4, bomb=4)
    picks = [world._pick_ptype(ship) for _ in range(400)]
    assert picks.count('engine') > 250


def test_five_level_tracks_and_engine_cap():
    from src.upgrades import UpgradeManager, MAX_UPGRADE_LEVEL
    from src.player import weapon_tier
    assert MAX_UPGRADE_LEVEL == 5
    up = UpgradeManager()
    seen = []
    for _ in range(7):
        seen.append((up.player_speed, up.bullet_count, up.shoot_delay))
        up.upgrade('engine')
        up.upgrade('weapon')
    assert up.levels['engine'] == 5 and up.upgrade('engine') is False
    assert up.speed_multiplier == pytest.approx(1.4)
    # Ogni livello cambia qualcosa di visibile
    assert len(set(seen[:6])) == 6
    assert [weapon_tier(n) for n in range(6)] == [1, 2, 3, 4, 5, 6]


def test_maxed_pickup_gives_points():
    from settings import MAXED_PICKUP_POINTS
    from src.powerup import PowerUp
    world = quiet_world()
    p = world.ships[0].player
    p.upgrades.levels['engine'] = 5
    world.powerups.add(PowerUp(*p.rect.center, ptype='engine'))
    ev = run(world, 1, collect=('pickup_collected',))
    assert ev[0][4]['maxed'] and world.score == MAXED_PICKUP_POINTS


def test_extra_life_thresholds_and_cap():
    from settings import EXTRA_LIFE_SCORES, LIVES_CAP
    from src.sim.world import extra_life_threshold
    assert [extra_life_threshold(i) for i in range(len(EXTRA_LIFE_SCORES))] == list(EXTRA_LIFE_SCORES)
    world = quiet_world()
    p = world.ships[0].player
    lives = p.lives
    world.score = EXTRA_LIFE_SCORES[0] - 1
    world.step(({},))
    assert p.lives == lives
    world.score += 1
    ev = run(world, 1, collect=('extra_life',))
    assert p.lives == lives + 1 and len(ev) == 1
    world.score = 10 ** 7
    world.step(({},))
    assert p.lives == LIVES_CAP


def _kill_once(world):
    ship = world.ships[0]
    world.enemy_fire(ship.player.rect.right + 8, ship.player.rect.centery, 180)
    return run(world, 10, collect=('ship_hit', 'weapon_down', 'bomb_used'))


def test_death_costs_a_weapon_level_except_easy():
    for diff, expected in (("normal", 2), ("hard", 2), ("easy", 3)):
        world = quiet_world(diff)
        p = world.ships[0].player
        p.upgrades.levels['weapon'] = 3
        p.bombs = 0
        ev = _kill_once(world)
        assert any(e[0] == 'ship_hit' for e in ev), diff
        assert p.upgrades.levels['weapon'] == expected, diff
        # Vita persa: proiettili nemici ripuliti
        assert len(world.enemy_bullets) == 0


def test_easy_auto_bomb_saves_the_life():
    world = quiet_world("easy")
    p = world.ships[0].player
    p.upgrades.levels['bomb'] = 1
    p.bombs = 1
    lives = p.lives
    ev = _kill_once(world)
    assert p.lives == lives and p.bombs == 0
    assert [e[4]['auto'] for e in ev if e[0] == 'bomb_used'] == [True]
    world = quiet_world("normal")
    p = world.ships[0].player
    p.upgrades.levels['bomb'] = 1
    p.bombs = 1
    _kill_once(world)
    assert p.bombs == 1 and p.lives == 2


def test_difficulty_table():
    from src.sim.difficulty import get_difficulty, DIFFICULTY_NAMES
    from src.sim.world import World
    assert DIFFICULTY_NAMES == ("easy", "normal", "hard")
    lives = {d: World(n_ships=1, seed=1, difficulty=d).ships[0].player.lives for d in DIFFICULTY_NAMES}
    assert lives == {"easy": 5, "normal": 3, "hard": 2}
    e, n, h = (get_difficulty(d) for d in DIFFICULTY_NAMES)
    assert e.bullet_speed < n.bullet_speed < h.bullet_speed
    assert e.fire_rate < n.fire_rate < h.fire_rate
    assert e.telegraph > n.telegraph == h.telegraph == 1.0
    assert e.auto_bomb and not n.auto_bomb and not h.auto_bomb
    assert h.elite_bonus > n.elite_bonus == e.elite_bonus == 0
    assert e.score_mult < n.score_mult == 1.0 < h.score_mult
    assert not e.weapon_loss and n.weapon_loss and h.weapon_loss
    with pytest.raises(ValueError):
        get_difficulty("nightmare")
    # Easy: telegraph piu' lunghi (mai sotto 0.5 s)
    we, wn = quiet_world("easy"), quiet_world("normal")
    assert spawn(we, "gunner").telegraph > spawn(wn, "gunner").telegraph >= 30
    # Moltiplicatore di punteggio
    wh = quiet_world("hard")
    wh.add_score(100)
    assert wh.score == 150


def test_training_env_is_normal():
    from src.game_env import GameEnv
    env = GameEnv()
    assert env.world.difficulty.name == "normal"
    env.close()


# ---------------------------------------------------------------------------
# Director
# ---------------------------------------------------------------------------

def test_rank_rises_with_time_and_biome_every_two_ranks():
    from src.sim import director as D
    from src.sim.world import World
    world = World(n_ships=1, seed=2, listen=True)
    # Nave intoccabile: il rank deve salire a tempo, non a punteggio
    world._take_hit = lambda ship, now, source: True
    ranks, biomes = [], []
    for _ in range(D.RANK_TICKS * 5):
        world.step(({},))
        for e in world.events:
            if e[0] == 'level_up':
                ranks.append((world.tick, e[4]['rank']))
            elif e[0] == 'biome_change':
                biomes.append(e[4]['rank'])
    assert ranks == [(D.RANK_TICKS * k, k + 1) for k in range(1, 6)]
    assert world.level_manager.level == world.rank == world.director.rank
    assert biomes[:2] == [3, 5]
    assert world.score < 10 ** 6


def test_beyond_rank_30_only_elite_grows():
    from src.sim.world import World
    world = World(n_ships=1, seed=1)
    d = world.director
    params = {}
    for rank in (30, 45):
        d.rank = rank
        d._cache()
        params[rank] = (d.speed_mult, d.fire_mult, d.bullet_speed, d.wave_budget, d.wave_gap,
                        d.hazard_spawn, d.unlocked, d.group_max, d.elite_chance)
    assert params[30][:-1] == params[45][:-1]
    assert params[45][-1] > params[30][-1]


def test_speed_and_bullet_caps():
    from settings import ENEMY_BULLET_CAP
    from src.sim.enemies import SPEED_CAP, CHARGE_SPEED_CAP
    from src.sim.world import World
    world = World(n_ships=1, seed=1, difficulty="hard")
    d = world.director
    d.rank = 200
    d._cache()
    assert d.bullet_speed <= SPEED_CAP
    for kind in ("drone", "weaver", "diver", "charger", "gunner", "bulwark"):
        e = spawn(world, kind)
        assert e.speed <= SPEED_CAP
        if kind == "charger":
            assert e.charge_speed <= CHARGE_SPEED_CAP
    # Reazione >= 0.5 s: una minaccia al tetto percorre al massimo 120 px in 30 passi
    assert SPEED_CAP * 30 <= 120 + 1e-9
    world = quiet_world()
    for _ in range(ENEMY_BULLET_CAP + 20):
        world.enemy_fire(320, 180, 180)
    assert len(world.enemy_bullets) == ENEMY_BULLET_CAP


def test_formations_are_reusable_primitives():
    from src.sim import patterns
    assert set(patterns.FORMATIONS) == {"line", "column", "vee", "stagger", "pincer"}
    for name in patterns.FORMATIONS:
        for n in (1, 2, 5):
            slots = patterns.formation(name, n, 180)
            assert len(slots) == n
            assert all(patterns.Y_MARGIN <= s.y <= SCREEN_HEIGHT - patterns.Y_MARGIN for s in slots)
            assert all(s.delay >= 0 and s.side in (1, -1) for s in slots)
    assert {s.delay for s in patterns.line(4, 180)} == {0}
    assert {s.y for s in patterns.column(4, 180)} == {180}
    pin = patterns.pincer(4)
    assert {s.side for s in pin} == {1, -1}


def test_director_waves_use_unlocked_archetypes():
    from src.sim import director as D
    from src.sim.world import World
    world = World(n_ships=1, seed=5)
    world._take_hit = lambda ship, now, source: True
    kinds_by_rank = {}
    orig = world.spawn_enemy

    def spy(kind, y, **kw):
        kinds_by_rank.setdefault(world.director.rank, set()).add(kind)
        return orig(kind, y, **kw)
    world.spawn_enemy = spy
    for _ in range(D.RANK_TICKS * 6):
        world.step(({},))
    for rank, kinds in kinds_by_rank.items():
        assert all(D.UNLOCK_RANK[k] <= rank for k in kinds), (rank, kinds)
    assert set().union(*kinds_by_rank.values()) == set(D.UNLOCK_RANK)
    assert world.director.waves > 20


def test_bomb_freeze_delays_spawns():
    from src.sim.world import World
    world = World(n_ships=1, seed=8)
    world._take_hit = lambda ship, now, source: True
    for _ in range(300):
        world.step(({},))
    d = world.director
    pending = [p[0] for p in d.pending]
    nw, nh = d.next_wave, d.next_hazard
    spawned = world.enemies_spawned
    world.bomb_freeze_until = world.tick + 31
    for _ in range(30):
        world.step(({},))
    # Durante il freeze niente spawn: ondate, campi e coda slittano di 30 tick
    assert world.enemies_spawned == spawned
    assert (d.next_wave, d.next_hazard) == (nw + 30, nh + 30)
    assert [p[0] for p in d.pending] == [t + 30 for t in pending]


# ---------------------------------------------------------------------------
# Determinismo e soak
# ---------------------------------------------------------------------------

def test_coop_and_difficulties_are_deterministic():
    from src.sim.world import World
    from tools import record_golden

    def play(diff):
        w = World(n_ships=2, seed=21, difficulty=diff)
        pol = record_golden.make_policy("random", 3)
        for _ in range(1500):
            w.step((pol(None), {'shoot': True, 'vertical': 1 if (w.tick // 30) % 2 else -1}))
            if w.done:
                break
        return (w.tick, w.score, w.rank, sorted(tuple(e.rect) + (e.hp,) for e in w.enemies),
                sorted(tuple(a.rect) + (a.hp,) for a in w.asteroids))
    for diff in ("easy", "normal", "hard"):
        assert play(diff) == play(diff)
    assert play("easy") != play("hard")


@pytest.mark.slow
def test_soak_10_seeds_5_minutes_no_growth():
    """10 seed x 5 minuti con nave intoccabile: niente eccezioni, gruppi limitati.

    Con la nave che non muore il mondo arriva a rank 13 e tiene vivi piu'
    nemici di una partita vera: i gruppi devono restare entro tetti
    ragionevoli e gli oggetti Python non devono crescere col tempo.
    """
    from settings import ENEMY_BULLET_CAP
    from src.sim.world import World
    from tools import record_golden
    for seed in range(10):
        world = World(n_ships=1, seed=seed, listen=True)
        world._take_hit = lambda ship, now, source: True
        policy = record_golden.make_policy("random", seed)
        peak = {}
        objects = []
        for t in range(18000):
            world.step((policy(None),))
            assert not world.done
            if t % 600 == 0:
                for name in ('enemies', 'asteroids', 'powerups', 'enemy_bullets'):
                    peak[name] = max(peak.get(name, 0), len(getattr(world, name)))
                peak['bullets'] = max(peak.get('bullets', 0), len(world.ships[0].bullets))
                peak['pending'] = max(peak.get('pending', 0), len(world.director.pending))
            if t in (6000, 17999):
                gc.collect()
                objects.append(len(gc.get_objects()))
        assert world.rank == 13
        assert peak['enemy_bullets'] <= ENEMY_BULLET_CAP
        assert peak['enemies'] < 80 and peak['asteroids'] < 60
        assert peak['powerups'] < 40 and peak['bullets'] < 120 and peak['pending'] < 60
        assert objects[1] < objects[0] * 1.2 + 2000, (seed, objects)
        world.close()
