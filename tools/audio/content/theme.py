"""Leitmotiv di Yellow Star, condiviso da tutti i brani e dagli stinger.

`THEME_HOOK` sono le battute 1-4 del brano "title" (La minore, sopra
Am | F | C | G): arpeggio ascendente La-Do-Mi tenuto, discesa Re-Do,
risposta su Do maggiore che ricade sul Sol. Gli altri brani lo riprendono
trasposto, aumentato, spezzato o armonizzato in modo diverso
(tools/audio/content/soundtrack.py).
"""

# Tema: 4 battute su Am | F | C | G, griglia di sedicesimi (step, durata, nota)
THEME_HOOK = [
    [(0, 2, "A4"), (2, 2, "C5"), (4, 6, "E5"), (10, 2, "D5"), (12, 4, "C5")],
    [(0, 4, "C5"), (4, 6, "A4"), (12, 2, "G4"), (14, 2, "A4")],
    [(0, 2, "E5"), (2, 2, "G5"), (4, 4, "E5"), (8, 4, "D5"), (12, 4, "C5")],
    [(0, 6, "D5"), (6, 2, "B4"), (8, 8, "G4")],
]

# Arpeggio a sedicesimi sulle note dell'accordo (ottava della traccia)
_ARP = ["c0", "c1", "c2", "c3", "c2", "c1", "c0", "c2",
        "c0", "c1", "c2", "c3", "c2+1", "c2", "c1", "c2"]
