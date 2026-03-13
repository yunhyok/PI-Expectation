"""Via inductance/resistance model (Goldfarb-Pucel).

Ref: Goldfarb & Pucel, "Modeling Via Hole Grounds in Microstrip,"
     IEEE MGWL vol.1 no.6, 1991.
"""

import numpy as np

MU_0 = 4 * np.pi * 1e-7  # H/m


def via_inductance(h: float, r: float) -> float:
    """
    Single via self-inductance (Goldfarb-Pucel formula).

    Parameters
    ----------
    h : float
        Via height [m]. Must be > 0.
    r : float
        Hole radius [m]. Must be > 0.

    Returns
    -------
    float
        Inductance [H].

    Raises
    ------
    ValueError
        If h or r is non-positive.
    """
    if h <= 0 or r <= 0:
        raise ValueError(f"via_inductance: h={h} and r={r} must both be > 0")
    return (MU_0 * h / (2 * np.pi)) * (
        np.log(2 * h / r) + 0.5 + (r / (3 * h)) - np.log(1 + r / h)
    )


def via_resistance(h: float, r_outer: float, r_inner: float,
                   conductivity: float, freq: np.ndarray) -> np.ndarray:
    """
    Frequency-dependent via resistance considering skin depth.

    Parameters
    ----------
    h : float
        Via height [m]. Must be > 0.
    r_outer : float
        Plated hole outer radius [m]. Must be > 0.
    r_inner : float
        Drill radius (if hollow) or 0 (if filled) [m]. Must be >= 0 and < r_outer.
    conductivity : float
        Metal conductivity [S/m]. Must be > 0.
    freq : np.ndarray
        Frequency array [Hz]. All values must be > 0.

    Returns
    -------
    np.ndarray
        Resistance array [ohm] per frequency.
    """
    if h <= 0:
        raise ValueError(f"via_resistance: h={h} must be > 0")
    if r_outer <= 0:
        raise ValueError(f"via_resistance: r_outer={r_outer} must be > 0")
    if r_inner < 0 or r_inner >= r_outer:
        raise ValueError(f"via_resistance: r_inner={r_inner} must be >= 0 and < r_outer={r_outer}")
    if conductivity <= 0:
        raise ValueError(f"via_resistance: conductivity={conductivity} must be > 0")
    freq = np.asarray(freq, dtype=float)
    if np.any(freq <= 0):
        raise ValueError("via_resistance: all frequencies must be > 0")
    skin_depth = np.sqrt(1.0 / (np.pi * freq * MU_0 * conductivity))
    wall = r_outer - r_inner
    t_eff = np.minimum(skin_depth, wall)
    area = np.pi * (r_outer ** 2 - (r_outer - t_eff) ** 2)
    return h / (conductivity * area)


def parallel_via_impedance(n_vias: float, h: float, r: float,
                           conductivity: float, freq: np.ndarray) -> np.ndarray:
    """
    N parallel vias (fractional N allowed — average count).
    Assumes filled vias (r_inner=0).
    Returns: complex impedance array Z(f) = R(f)/N + j*2*pi*f*L/N
    """
    if n_vias <= 0:
        return np.full(len(freq), np.inf + 0j)
    L = via_inductance(h, r)
    R = via_resistance(h, r, 0, conductivity, freq)
    return (R + 1j * 2 * np.pi * freq * L) / n_vias
