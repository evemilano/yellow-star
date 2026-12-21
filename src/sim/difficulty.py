"""Livelli di difficolta' dell'Endless (e della campagna): Easy, Normal, Hard.

Una `Difficulty` e' una tabella di moltiplicatori letta dal World, dagli
archetipi (src/sim/enemies.py) e dal director (src/sim/director.py). Il
training usa sempre Normal (World(difficulty='normal'), il default).

| | Easy | Normal | Hard |
|---|---|---|---|
| vite iniziali | 5 | 3 | 2 |
| velocita' proiettili nemici | x0.8 | x1 | x1.2 |
| cadenza di fuoco nemica | x0.7 | x1 | x1.3 |
| durata dei telegraph | x1.5 | x1 (0.5 s) | x1 (mai sotto 0.5 s) |
| auto-bomba al colpo mortale | si' | no | no |
| quota di elite in piu' | 0 | 0 | +0.15 |
| moltiplicatore di punteggio | x0.5 | x1 | x1.5 |
| -1 livello arma alla morte | no | si' | si' |
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Difficulty:
    name: str
    lives: int
    bullet_speed: float      # moltiplicatore della velocita' dei proiettili nemici
    fire_rate: float         # moltiplicatore della cadenza (i ritardi si dividono)
    telegraph: float         # moltiplicatore dei telegraph (>= 1: mai sotto 0.5 s)
    auto_bomb: bool          # il colpo che costerebbe una vita consuma una bomba
    elite_bonus: float       # quota di elite aggiunta a quella del rank
    score_mult: float        # moltiplicatore di tutti i punti
    weapon_loss: bool        # alla morte la nave perde un livello d'arma


EASY = Difficulty("easy", lives=5, bullet_speed=0.8, fire_rate=0.7, telegraph=1.5,
                  auto_bomb=True, elite_bonus=0.0, score_mult=0.5, weapon_loss=False)
NORMAL = Difficulty("normal", lives=3, bullet_speed=1.0, fire_rate=1.0, telegraph=1.0,
                    auto_bomb=False, elite_bonus=0.0, score_mult=1.0, weapon_loss=True)
HARD = Difficulty("hard", lives=2, bullet_speed=1.2, fire_rate=1.3, telegraph=1.0,
                  auto_bomb=False, elite_bonus=0.15, score_mult=1.5, weapon_loss=True)

DIFFICULTIES = {d.name: d for d in (EASY, NORMAL, HARD)}
DIFFICULTY_NAMES = tuple(DIFFICULTIES)


def get_difficulty(value="normal"):
    """Difficulty da nome ('easy', 'normal', 'hard') o gia' Difficulty."""
    if isinstance(value, Difficulty):
        return value
    try:
        return DIFFICULTIES[str(value).lower()]
    except KeyError:
        raise ValueError(f"difficolta' sconosciuta: {value!r}") from None
