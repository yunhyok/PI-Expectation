"""Parallel-plate capacitance + cavity resonance model.

Ref: Lei et al., "An Integrated Approach for Power Distribution Network Analysis,"
     IEEE EPEP, 1997-2002.
Ref: Kim et al., "Modeling of Power Distribution Networks for PCBs,"
     IEEE Trans. CPMT, 2001.
"""

import numpy as np

MU_0 = 4 * np.pi * 1e-7  # H/m
EPS_0 = 8.854e-12          # F/m
C_LIGHT = 3e8               # m/s


def plane_capacitance(area: float, d: float, eps_r: float) -> float:
    """
    Parallel-plate capacitance.

    Parameters
    ----------
    area : float
        Plane area [m^2]. Must be > 0.
    d : float
        Dielectric thickness [m]. Must be > 0.
    eps_r : float
        Relative permittivity (Dk). Must be > 0.

    Returns
    -------
    float
        Capacitance [F].
    """
    if area <= 0:
        raise ValueError(f"plane_capacitance: area={area} must be > 0")
    if d <= 0:
        raise ValueError(f"plane_capacitance: d={d} must be > 0")
    if eps_r <= 0:
        raise ValueError(f"plane_capacitance: eps_r={eps_r} must be > 0")
    return EPS_0 * eps_r * area / d


def spreading_inductance(d: float, r_eff: float, r_cluster: float) -> float:
    """
    Radial transmission-line spreading inductance.
    d: plane separation [m]
    r_eff: effective plane radius = sqrt(A / pi) [m]
    r_cluster: via cluster radius [m]
    Returns: inductance [H]
    """
    if r_cluster <= 0 or r_eff <= r_cluster:
        return 0.0
    return (MU_0 * d / (2 * np.pi)) * np.log(r_eff / r_cluster)


def cavity_impedance(W: float, L: float, d: float, eps_r: float,
                     tan_d: float, conductivity: float,
                     freq: np.ndarray,
                     x1: float, y1: float,
                     x2: float, y2: float,
                     m_max: int = 20, n_max: int = 20) -> np.ndarray:
    """
    Cavity model impedance between two via port locations.

    Parameters
    ----------
    W, L : float
        Plane dimensions [m]. Must be > 0.
    d : float
        Plane separation [m]. Must be > 0.
    eps_r : float
        Relative permittivity. Must be > 0.
    tan_d : float
        Loss tangent. Must be >= 0.
    conductivity : float
        Metal conductivity [S/m]. Must be > 0.
    freq : np.ndarray
        Frequency array [Hz]. All values must be > 0.
    x1, y1, x2, y2 : float
        Port positions [m] (from corner origin). Must be within [0, W] x [0, L].
    m_max, n_max : int
        Max mode indices. Must be >= 0.

    Returns
    -------
    np.ndarray
        Z(f) complex impedance array.
    """
    if W <= 0 or L <= 0:
        raise ValueError(f"cavity_impedance: W={W} and L={L} must be > 0")
    if d <= 0:
        raise ValueError(f"cavity_impedance: d={d} must be > 0")
    if eps_r <= 0:
        raise ValueError(f"cavity_impedance: eps_r={eps_r} must be > 0")
    if tan_d < 0:
        raise ValueError(f"cavity_impedance: tan_d={tan_d} must be >= 0")
    if conductivity <= 0:
        raise ValueError(f"cavity_impedance: conductivity={conductivity} must be > 0")
    if m_max < 0 or n_max < 0:
        raise ValueError(f"cavity_impedance: m_max={m_max} and n_max={n_max} must be >= 0")

    freq = np.asarray(freq, dtype=float)
    if np.any(freq <= 0):
        raise ValueError("cavity_impedance: all frequencies must be > 0")
    omega = 2 * np.pi * freq
    Z = np.zeros(len(freq), dtype=complex)

    for m in range(m_max + 1):
        for n in range(n_max + 1):
            if m == 0 and n == 0:
                # DC mode: simple parallel plate
                Z += d / (1j * omega * EPS_0 * eps_r * (1 - 1j * tan_d) * W * L)
                continue

            k_mn = np.sqrt((m * np.pi / W) ** 2 + (n * np.pi / L) ** 2)
            # Mode amplitude at port locations
            eps_m = 1 if m == 0 else 2
            eps_n = 1 if n == 0 else 2

            phi1 = np.cos(m * np.pi * x1 / W) * np.cos(n * np.pi * y1 / L)
            phi2 = np.cos(m * np.pi * x2 / W) * np.cos(n * np.pi * y2 / L)

            # Loss: conductor + dielectric
            delta_c = 1 / np.sqrt(np.pi * freq * MU_0 * conductivity)
            Q_c = d / delta_c
            Q_d = 1.0 / tan_d
            Q_total = 1.0 / (1.0 / Q_c + 1.0 / Q_d)

            # Mode impedance contribution
            num = eps_m * eps_n * phi1 * phi2
            denom = (W * L) * (k_mn ** 2 - omega ** 2 * MU_0 * EPS_0 * eps_r *
                               (1 - 1j / Q_total))

            Z += (1j * omega * MU_0 * d * num) / denom

    return Z
