"""Libreria di sintesi offline (numpy + scipy) per effetti e musica synthwave.

Moduli:
- `core`: costanti, note, decibel, inviluppi, utilita' di mix e PCM;
- `osc`: oscillatori polyBLEP (saw, pulse), supersaw a 7 voci, basso FM,
  pluck, lead con portamento;
- `filters`: Butterworth statici e passa-basso/alto risonanti con inviluppo;
- `fx`: sidechain, chorus, delay ping-pong, riverbero a convoluzione e gated,
  soft-clip, limiter, master;
- `drums`: kick, snare con riverbero gated, hi-hat, tom;
- `score`: partiture come dati, lint, rendering dei loop su due giri, stem.
"""

from .core import SR  # noqa: F401
