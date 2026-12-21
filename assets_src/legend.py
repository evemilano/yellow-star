"""Legenda comune per gli sprite ASCII.

`.` e spazio = trasparente. Cifre `0`..`7` = neutri n0..n7. Ogni rampa ha
5 caratteri, dal tono 0 (scuro) al tono 4 (caldo); i toni 3 e 4 sono emissivi.

    cy ciano    z a k c C
    bl blu      L B b d D
    vi viola    V v w x X
    mg magenta  M m p q Q
    rd rosso    R r t e E
    or arancio  O h H o F
    ye giallo   J j u y Y
    gr lime     G s S l W
"""

RAMP_CHARS = {
    "cy": "zakcC",
    "bl": "LBbdD",
    "vi": "VvwxX",
    "mg": "MmpqQ",
    "rd": "RrteE",
    "or": "OhHoF",
    "ye": "JjuyY",
    "gr": "GsSlW",
}

LEGEND = {".": None, " ": None}
for _i in range(8):
    LEGEND[str(_i)] = f"n{_i}"
for _r, _chars in RAMP_CHARS.items():
    for _t, _ch in enumerate(_chars):
        assert _ch not in LEGEND, _ch
        LEGEND[_ch] = f"{_r}{_t}"
