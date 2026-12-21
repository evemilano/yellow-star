"""Da input (rete neurale o tastiera) al dict di azioni di una nave del World.

Il dict di azioni e' il contratto unico tra chi controlla una nave e il
nucleo di simulazione (`src/sim/world.py`):
    'vertical':   -1 (su), 0, 1 (giu')
    'horizontal': -1 (sinistra), 0, 1 (destra)
    'shoot', 'missile', 'bomb': bool

`decode_actions` e' l'unica decodifica degli output della rete: la usano il
trainer (worker, visuale, imitation bonus) e la nave AI in coop. Le azioni
della tastiera e del gamepad le costruisce `src/input.py`
(`InputManager.game_actions`).
"""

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


def threshold_policy(obs):
    """Politica a soglie scritta a mano sul vettore di osservazione (v3, 28).

    Riferimento senza rete (golden v2, test, `main.py --shots`): spara
    sempre; schiva cambiando corsia quando la corsia della nave (indice 15)
    e' minacciata da vicino, verso la corsia adiacente piu' libera; insegue
    il potenziamento e il pickup missili piu' vicini; resta nel terzo
    sinistro dello schermo; lancia un missile quando ne ha e un nemico e'
    davanti in corsia; usa la bomba quando tre corsie centrali sono
    bloccate da vicino. Funzione pura dell'osservazione: deterministica.
    """
    x, y = obs[0], obs[1]
    lanes = obs[12:19]          # corsie -3..+3, nave al centro (indice 3)
    here = lanes[3]
    vertical = 0
    horizontal = 0
    if here > 0.55:
        # Corsia minacciata: verso la corsia adiacente piu' libera (a parita'
        # verso il centro dello schermo)
        up = min(lanes[1], lanes[2])
        down = min(lanes[4], lanes[5])
        if up < down or (up == down and y > 0.5):
            vertical = -1
        else:
            vertical = 1
        if here > 0.9 and x > 0.08:
            horizontal = -1
    else:
        # Inseguimento: potenziamento se presente, altrimenti pickup missili
        if obs[23] > 0.5:
            tx, ty = obs[24], obs[25]
        else:
            tx, ty = obs[26], obs[27]
        if (tx or ty) and -0.05 < tx < 0.35:
            if ty < -0.02 and lanes[2] < 0.5:
                vertical = -1
            elif ty > 0.02 and lanes[4] < 0.5:
                vertical = 1
            if tx > 0.03 and x < 0.45:
                horizontal = 1
            elif tx < -0.03:
                horizontal = -1
        else:
            # Allineamento col nemico piu' vicino davanti, se la corsia di
            # arrivo e' libera
            ex, ey = obs[19], obs[20]
            if ex > 0.05 and (ex or ey):
                if ey < -0.015 and lanes[2] < 0.5:
                    vertical = -1
                elif ey > 0.015 and lanes[4] < 0.5:
                    vertical = 1
            if x < 0.12:
                horizontal = 1
            elif x > 0.3:
                horizontal = -1
    missile = obs[5] > 0 and 0.0 < obs[19] < 0.35 and abs(obs[20]) < 0.04
    bomb = obs[6] > 0 and sum(1 for v in lanes[2:5] if v > 0.8) >= 3
    return {
        'vertical': vertical,
        'horizontal': horizontal,
        'shoot': True,
        'missile': bool(missile),
        'bomb': bool(bomb),
    }
