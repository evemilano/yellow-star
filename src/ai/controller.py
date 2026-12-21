"""Da input (rete neurale o tastiera) al dict di azioni di una nave del World.

Il dict di azioni e' il contratto unico tra chi controlla una nave e il
nucleo di simulazione (`src/sim/world.py`):
    'vertical':   -1 (su), 0, 1 (giu')
    'horizontal': -1 (sinistra), 0, 1 (destra)
    'shoot', 'missile', 'bomb': bool

`decode_actions` e' l'unica decodifica degli output della rete: la usano il
trainer (worker, visuale, imitation bonus) e la nave AI in coop.
"""

import pygame

# Soglie della decodifica: movimento a +-0.2, sparo 0.3, missile e bomba 0.5.
# Con activation tanh gli output stanno in [-1, 1]
MOVE_THRESHOLD = 0.2
SHOOT_THRESHOLD = 0.3
MISSILE_THRESHOLD = 0.5
BOMB_THRESHOLD = 0.5


def decode_actions(output):
    """Converte i 5 output della rete in azioni di gioco."""
    v = output[0]
    if v < -MOVE_THRESHOLD:
        vertical = -1
    elif v > MOVE_THRESHOLD:
        vertical = 1
    else:
        vertical = 0
    h = output[1]
    if h < -MOVE_THRESHOLD:
        horizontal = -1
    elif h > MOVE_THRESHOLD:
        horizontal = 1
    else:
        horizontal = 0
    return {
        'vertical': vertical,
        'horizontal': horizontal,
        'shoot': output[2] > SHOOT_THRESHOLD,
        'missile': output[3] > MISSILE_THRESHOLD,
        'bomb': output[4] > BOMB_THRESHOLD,
    }


class NetworkController:
    """Nave guidata da una rete: osservazione -> output -> azioni.

    `net` e' una funzione obs -> lista di output (per esempio la rete
    compilata di `compile_network`).
    """

    def __init__(self, net):
        self.net = net

    def __call__(self, obs):
        return decode_actions(self.net(obs))


def keyboard_actions(keys, missile_pressed, bomb_pressed):
    """Azioni della nave umana dai tasti tenuti e dai keydown del passo.

    Con tasti opposti premuti vincono giu' e destra (precedenza storica di
    Player.update): e' anche l'azione che HumanRecorder registra.
    """
    vertical = 0
    if keys[pygame.K_UP]:
        vertical = -1
    if keys[pygame.K_DOWN]:
        vertical = 1
    horizontal = 0
    if keys[pygame.K_LEFT]:
        horizontal = -1
    if keys[pygame.K_RIGHT]:
        horizontal = 1
    return {
        'vertical': vertical,
        'horizontal': horizontal,
        'shoot': bool(keys[pygame.K_SPACE]),
        'missile': missile_pressed,
        'bomb': bomb_pressed,
    }
