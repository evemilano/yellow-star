"""Pezzi dell'evoluzione che neat-python non ha: usati da src/neat_trainer.py.

- `DefaultGenome`: il genoma di neat con mutazioni di ampiezza variabile e
  con la stima di fitness che passa dai genitori ai figli;
- `estimate_fitness`: stima della bravura vera di ogni genoma dagli episodi
  giocati (pochi e rumorosi) e dalla stima dei genitori;
- `merge_species`: riduce le specie in eccesso fondendo le piu' simili;
- `seed_population`: popolazione iniziale fatta di copie mutate di un genoma
  di partenza (la rete imitata, tools/imitate.py) invece che di reti a caso.

Nessuno di questi legge il gioco: funzioni pure su genomi, specie e numeri.
"""

import itertools
import math
import random

import neat

# Ampiezza delle mutazioni di un figlio: moltiplica weight_mutate_power e
# bias_mutate_power di neat_config.txt. Nessun valore va bene per tutte le
# reti: misurato sulla rete imitata, i figli conservano in media il 55% della
# fitness del genitore con 0.03, il 21% con 0.1 e niente con 1, mentre una rete
# a caso con 0.03 non cambia. Percio' l'ampiezza fa parte del genoma: il figlio
# eredita quella del genitore piu' bravo con una variazione log-normale
# (MUTATION_SCALE_STEP), e la selezione tiene quella adatta. Una quota di figli
# la estrae da capo, per non restare bloccati su mutazioni che non cambiano niente
MUTATION_SCALE_MIN = 0.01
MUTATION_SCALE_MAX = 1.0
MUTATION_SCALE_STEP = 0.5
MUTATION_SCALE_FRESH = 0.15


class DefaultGenome(neat.DefaultGenome):
    """neat.DefaultGenome con mutazione a scala variabile e stima ereditata.

    Il nome deve restare DefaultGenome: neat cerca nel file di
    configurazione la sezione con il nome della classe, e game.py, le scene e
    l'autodiagnosi leggono lo stesso file con neat.DefaultGenome.

    Attributi in piu' (salvati nei checkpoint con il genoma):
        est: (media, varianza) della fitness stimata, None se mai valutato
        prior: media delle stime dei genitori, None senza genitori valutati
        scale: ampiezza delle mutazioni con cui e' nato, None se mai mutato
    """

    est = None
    prior = None
    scale = None

    def configure_crossover(self, genome1, genome2, config):
        super().configure_crossover(genome1, genome2, config)
        known = [g.est[0] for g in (genome1, genome2) if getattr(g, 'est', None)]
        self.prior = sum(known) / len(known) if known else None
        best = max((genome1, genome2), key=lambda g: g.fitness if g.fitness is not None
                   else -math.inf)
        self.scale = getattr(best, 'scale', None)

    def mutate(self, config):
        if self.scale is None or random.random() < MUTATION_SCALE_FRESH:
            scale = math.exp(random.uniform(math.log(MUTATION_SCALE_MIN),
                                            math.log(MUTATION_SCALE_MAX)))
        else:
            scale = self.scale * math.exp(random.gauss(0.0, MUTATION_SCALE_STEP))
        self.scale = scale = max(MUTATION_SCALE_MIN, min(MUTATION_SCALE_MAX, scale))
        weight_power, bias_power = config.weight_mutate_power, config.bias_mutate_power
        config.weight_mutate_power = weight_power * scale
        config.bias_mutate_power = bias_power * scale
        try:
            super().mutate(config)
        finally:
            config.weight_mutate_power = weight_power
            config.bias_mutate_power = bias_power


def estimate_fitness(genomes, episodes, commit=True):
    """Fitness stimata di ogni genoma, meno sensibile alla fortuna della media.

    `genomes`: lista di genomi; `episodes[i]`: fitness degli episodi giocati
    adesso dal genoma i. Con reti forti la fitness di una partita varia di
    ~6000 tra un seed e l'altro: con 4 partite la classifica premiava chi
    aveva avuto fortuna. La stima e' un filtro di Kalman scalare:

        stima = attesa + k * (media degli episodi - attesa)
        k = var_attesa / (var_attesa + rumore / numero di episodi)

    - figlio nuovo: attesa = stima media dei genitori + scarto medio dei figli
      della generazione rispetto ai genitori (il costo della mutazione);
      var_attesa = quanto i figli variano davvero attorno all'attesa,
      ricavata dai dati togliendo il rumore delle partite;
    - elite: attesa e varianza sono la sua stima precedente, che si affina a
      ogni generazione giocata;
    - senza genitori valutati: attesa = media della popolazione.

    All'inizio i genomi sono molto diversi tra loro e il rumore e' piccolo:
    k e' vicino a 1 e la stima e' la media. Con `commit` la stima viene
    scritta su `genome.est`. Ritorna la lista delle stime.
    """
    n = len(genomes)
    means = [sum(e) / len(e) for e in episodes]
    # Rumore di una partita: varianza tra gli episodi dello stesso genoma
    ss = sum(sum((x - m) ** 2 for x in e) for e, m in zip(episodes, means))
    dof = sum(len(e) - 1 for e in episodes)
    noise = ss / dof if dof > 0 else 0.0

    def spread(residuals, counts):
        """Varianza vera dei residui: quella osservata meno il rumore."""
        if len(residuals) < 2:
            return None
        mu = sum(residuals) / len(residuals)
        var = sum((r - mu) ** 2 for r in residuals) / (len(residuals) - 1)
        return max(var - sum(noise / c for c in counts) / len(counts), 0.02 * var)

    children = [i for i, g in enumerate(genomes) if not g.est and g.prior is not None]
    orphans = [i for i, g in enumerate(genomes) if not g.est and g.prior is None]
    shift = var_child = None
    if children:
        res = [means[i] - genomes[i].prior for i in children]
        shift = sum(res) / len(res)
        var_child = spread(res, [len(episodes[i]) for i in children])
    base = sum(means[i] for i in orphans) / len(orphans) if orphans else 0.0
    var_orphan = spread([means[i] for i in orphans], [len(episodes[i]) for i in orphans])

    out = []
    for i in range(n):
        g = genomes[i]
        if g.est:
            expected, var = g.est
        elif g.prior is not None:
            expected, var = g.prior + shift, var_child
        else:
            expected, var = base, var_orphan
        r = noise / len(episodes[i])
        k = 1.0 if var is None or var + r <= 0 else var / (var + r)
        mean = expected + k * (means[i] - expected)
        out.append(mean)
        if commit:
            g.est = (mean, k * r)
    return out


def merge_species(species_set, genome_config, target):
    """Fonde le specie piu' simili finche' non ne restano `target`.

    In neat le specie in eccesso spariscono solo per stagnazione: con 17
    specie e 3 elite ciascuna un quarto della popolazione era fatto di copie.
    Va chiamata tra la valutazione e la riproduzione. La specie piu' vecchia
    assorbe i membri dell'altra. Ritorna il numero di fusioni.
    """
    species = species_set.species
    merged = 0
    if len(species) <= target:
        return 0
    ids = sorted(species)
    dist = {}
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            dist[a, b] = species[a].representative.distance(
                species[b].representative, genome_config)
    while len(species) > target:
        a, b = min(dist, key=lambda k: (dist[k], k))
        keep, drop = species[a], species.pop(b)
        keep.members.update(drop.members)
        for gid in drop.members:
            species_set.genome_to_species[gid] = a
        keep.last_improved = max(keep.last_improved, drop.last_improved)
        dist = {k: d for k, d in dist.items() if b not in k}
        merged += 1
    return merged


def seed_population(population, seed, config):
    """Sostituisce la popolazione iniziale con copie mutate di `seed`.

    La prima e' la copia esatta. Tutte hanno gli stessi numeri di innovazione
    del genoma di partenza, quindi l'incrocio allinea i geni; i contatori di
    innovazioni e nodi ripartono dopo quelli usati. `population`: una
    neat.Population appena creata.
    """
    gc = config.genome_config
    tracker = population.reproduction.innovation_tracker
    tracker.global_counter = max(
        [tracker.global_counter] + [c.innovation for c in seed.connections.values()])
    gc.innovation_tracker = tracker
    gc.node_indexer = itertools.count(max(seed.nodes) + 1)
    if seed.fitness is None:
        seed.fitness = 0.0
    size = len(population.population)
    genomes = {}
    for i in range(size):
        key = next(population.reproduction.genome_indexer)
        g = config.genome_type(key)
        g.configure_crossover(seed, seed, gc)
        g.prior = g.scale = None
        if i:
            g.mutate(gc)
        genomes[key] = g
        population.reproduction.ancestors[key] = ()
    population.population = genomes
    population.species = config.species_set_type(config.species_set_config, population.reporters)
    population.species.speciate(config, genomes, population.generation)
