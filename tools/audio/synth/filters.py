"""Filtri: Butterworth statici (scipy) e passa-basso risonante con inviluppo.

Il filtro variabile nel tempo e' un biquad RBJ ricalcolato a blocchi di
`TV_BLOCK` campioni con lo stato portato da un blocco al successivo: con
cutoff che cambiano in modo continuo il passaggio tra coefficienti non si
sente, e il costo resta quello di `lfilter`.
"""

import numpy as np
from scipy.signal import butter, lfilter, sosfilt

from .core import SR

TV_BLOCK = 64


def _sos(kind: str, fc, order: int):
    nyq = SR / 2.0
    if kind == "bandpass":
        lo, hi = fc
        return butter(order, [max(lo, 5.0), min(hi, nyq * 0.95)], btype="bandpass",
                      fs=SR, output="sos")
    return butter(order, min(max(fc, 5.0), nyq * 0.95), btype=kind, fs=SR, output="sos")


def lowpass(x: np.ndarray, fc: float, order: int = 2) -> np.ndarray:
    return sosfilt(_sos("lowpass", fc, order), x, axis=0)


def highpass(x: np.ndarray, fc: float, order: int = 2) -> np.ndarray:
    return sosfilt(_sos("highpass", fc, order), x, axis=0)


def bandpass(x: np.ndarray, lo: float, hi: float, order: int = 2) -> np.ndarray:
    return sosfilt(_sos("bandpass", (lo, hi), order), x, axis=0)


def one_pole_lp(x: np.ndarray, fc: float) -> np.ndarray:
    """Passa-basso a un polo (6 dB/ottava): smorzamento morbido delle code."""
    k = np.exp(-2.0 * np.pi * fc / SR)
    return lfilter([1.0 - k], [1.0, -k], x, axis=0)


def _rbj_lowpass(fc: float, q: float):
    w0 = 2.0 * np.pi * min(max(fc, 20.0), SR * 0.45) / SR
    alpha = np.sin(w0) / (2.0 * q)
    cw = np.cos(w0)
    b0 = (1.0 - cw) / 2.0
    b = np.array([b0, 1.0 - cw, b0])
    a = np.array([1.0 + alpha, -2.0 * cw, 1.0 - alpha])
    return b / a[0], a / a[0]


def _rbj_highpass(fc: float, q: float):
    w0 = 2.0 * np.pi * min(max(fc, 20.0), SR * 0.45) / SR
    alpha = np.sin(w0) / (2.0 * q)
    cw = np.cos(w0)
    b0 = (1.0 + cw) / 2.0
    b = np.array([b0, -(1.0 + cw), b0])
    a = np.array([1.0 + alpha, -2.0 * cw, 1.0 - alpha])
    return b / a[0], a / a[0]


def _filter_tv(x: np.ndarray, fc, q: float, design) -> np.ndarray:
    x = np.asarray(x, dtype=np.float64)
    n = len(x)
    fc_arr = np.asarray(fc, dtype=np.float64)
    if fc_arr.ndim == 0:
        b, a = design(float(fc_arr), q)
        return lfilter(b, a, x, axis=0)
    y = np.empty_like(x)
    zi_shape = (2,) + x.shape[1:]
    zi = np.zeros(zi_shape)
    for s in range(0, n, TV_BLOCK):
        e = min(n, s + TV_BLOCK)
        b, a = design(float(fc_arr[(s + e) // 2]), q)
        y[s:e], zi = lfilter(b, a, x[s:e], axis=0, zi=zi)
    return y


def lowpass_tv(x: np.ndarray, fc, q: float = 0.707) -> np.ndarray:
    """Passa-basso risonante con cutoff scalare o per campione (inviluppo)."""
    return _filter_tv(x, fc, q, _rbj_lowpass)


def highpass_tv(x: np.ndarray, fc, q: float = 0.707) -> np.ndarray:
    """Passa-alto risonante con cutoff scalare o per campione (sweep)."""
    return _filter_tv(x, fc, q, _rbj_highpass)


def dc_block(x: np.ndarray, fc: float = 20.0) -> np.ndarray:
    """Toglie la componente continua (passa-alto di Butterworth del 2 ordine)."""
    return highpass(x, fc, order=2)
