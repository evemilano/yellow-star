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


DODGE = 0.45        # pericolo della corsia della nave oltre cui si schiva
SAFE = 0.3          # pericolo massimo di una corsia in cui entrare
PANIC = 0.9         # pericolo oltre cui si arretra anche in orizzontale


def threshold_policy(obs):
    """Politica a soglie scritta a mano sul vettore di osservazione (v4, 36).

    Riferimento senza rete (golden, balance_report, test, attract mode e
    `main.py --shots` senza genoma, partner del training): spara sempre;
    schiva quando la corsia della nave (indice 15) ha un impatto vicino nel
    tempo o un telegraph la mira, verso la corsia adiacente con il pericolo
    piu' basso (guardando anche quella oltre); se e' libera insegue il
    potenziamento e il pickup missili piu' vicini, altrimenti si allinea con
    la corsia bersaglio migliore raggiungibile; resta nel terzo sinistro
    dello schermo; lancia un missile quando ne ha e il valore di un missile
    e' alto; usa la bomba quando le tre corsie centrali sono bloccate o lo
    schermo e' pieno e la corsia e' minacciata. Funzione pura
    dell'osservazione: deterministica.
    """
    x, y = obs[0], obs[1]
    lanes = obs[12:19]          # corsie -3..+3, nave al centro (indice 3)
    targets = obs[19:26]
    here = lanes[3]
    telegraph = obs[35]
    vertical = 0
    horizontal = 0
    if here > DODGE or telegraph > 0.0:
        # Corsia minacciata: verso la corsia adiacente piu' libera, pesando
        # anche quella oltre (a parita' verso il centro dello schermo)
        up = max(lanes[2], 0.5 * lanes[1])
        down = max(lanes[4], 0.5 * lanes[5])
        if up < down or (up == down and y > 0.5):
            vertical = -1
        else:
            vertical = 1
        if here > PANIC and x > 0.08:
            horizontal = -1
    else:
        # Inseguimento: potenziamento se presente, altrimenti pickup missili
        if obs[28] > 0.5:
            tx, ty = obs[29], obs[30]
        else:
            tx, ty = obs[31], obs[32]
        if (tx or ty) and -0.05 < tx < 0.35:
            if ty < -0.02 and lanes[2] < SAFE:
                vertical = -1
            elif ty > 0.02 and lanes[4] < SAFE:
                vertical = 1
            if tx > 0.03 and x < 0.45:
                horizontal = 1
            elif tx < -0.03:
                horizontal = -1
        else:
            # Corsia bersaglio migliore, con un costo per la distanza; ci si
            # sposta solo se la corsia adiacente nella sua direzione e' sicura
            best_k = 3
            best_v = targets[3]
            for k in (2, 4, 1, 5, 0, 6):
                v = targets[k] - 0.12 * abs(k - 3)
                if v > best_v + 0.05 and lanes[k] < SAFE:
                    best_k, best_v = k, v
            if best_k < 3 and lanes[2] < SAFE:
                vertical = -1
            elif best_k > 3 and lanes[4] < SAFE:
                vertical = 1
            if x < 0.12:
                horizontal = 1
            elif x > 0.3:
                horizontal = -1
    missile = obs[5] > 0 and obs[33] >= 0.6
    bomb = obs[6] > 0 and (
        sum(1 for v in lanes[2:5] if v > 0.8) >= 3
        or (here > 0.8 and obs[34] >= 0.8))
    return {
        'vertical': vertical,
        'horizontal': horizontal,
        'shoot': True,
        'missile': bool(missile),
        'bomb': bool(bomb),
    }
