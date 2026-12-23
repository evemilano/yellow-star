"""Rete a strati (40-32-5) <-> genoma neat.

La rete imitata (tools/imitate.py) e quella allenata con PPO
(src/ppo_trainer.py) hanno uno strato nascosto, tutto collegato. Sul disco sono
genomi neat normali: coop, demo e training NEAT li usano senza sapere da dove
vengono. Qui niente numpy: `layers_of` ritorna liste.
"""

from neat.innovation import InnovationTracker

from src.sim.obs import OBS_VERSION

HIDDEN = 32
FIRST_HIDDEN_KEY = 100
GAIN = 2.5                 # neat: tanh(2.5 z)


def to_genome(params, config, key=0):
    """Genoma neat con i pesi `params` = [[W1, b1], [W2, b2]] (W[ingresso][uscita])."""
    gc = config.genome_config
    gc.innovation_tracker = InnovationTracker()
    g = config.genome_type(key)

    def node(k, bias):
        n = g.create_node(gc, k)
        n.bias, n.response = float(bias), 1.0
        g.nodes[k] = n

    (w1, b1), (w2, b2) = params
    hidden = [FIRST_HIDDEN_KEY + i for i in range(len(b1))]
    for keys, biases in ((hidden, b1), (gc.output_keys, b2)):
        for k, bias in zip(keys, biases):
            node(k, bias)
    for src, dst, w in ((gc.input_keys, hidden, w1), (hidden, gc.output_keys, w2)):
        for i, a in enumerate(src):
            for j, b in enumerate(dst):
                g.add_connection(gc, a, b, float(w[i][j]), True)
    g.obs_version = OBS_VERSION
    g.fitness = 0.0
    return g


def layers_of(genome, config):
    """Inverso di to_genome: [[W1, b1], [W2, b2]] in liste, o None.

    None se il genoma non e' esprimibile come rete a uno strato: collegamenti
    diretti ingresso-uscita o tra nodi nascosti, attivazioni diverse da tanh,
    piu' di HIDDEN nodi nascosti (li aggiunge l'evoluzione di NEAT). I
    collegamenti assenti o spenti e i nodi nascosti mancanti valgono 0.
    """
    gc = config.genome_config
    outputs = list(gc.output_keys)
    hidden = sorted(k for k in genome.nodes if k not in outputs)
    if len(hidden) > HIDDEN:
        return None
    for n in genome.nodes.values():
        if n.activation != 'tanh' or n.aggregation != 'sum' or n.response != 1.0:
            return None
    col = {k: j for j, k in enumerate(hidden)}
    row = {k: i for i, k in enumerate(gc.input_keys)}
    w1 = [[0.0] * HIDDEN for _ in row]
    w2 = [[0.0] * len(outputs) for _ in range(HIDDEN)]
    for (a, b), c in genome.connections.items():
        if not c.enabled:
            continue
        if a in row and b in col:
            w1[row[a]][col[b]] = c.weight
        elif a in col and b in outputs:
            w2[col[a]][outputs.index(b)] = c.weight
        else:
            return None
    b1 = [genome.nodes[k].bias for k in hidden] + [0.0] * (HIDDEN - len(hidden))
    return [[w1, b1], [w2, [genome.nodes[k].bias for k in outputs]]]
