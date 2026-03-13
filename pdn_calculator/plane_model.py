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
    area: plane area [m^2]
    d: dielectric thickness [m]
    eps_r: relative permittivity (Dk)
    Returns: capacitance [F]
    """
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

    W, L: plane dimensions [m]
    d: plane separation [m]
    eps_r, tan_d: dielectric properties
    conductivity: metal conductivity [S/m]
    x1, y1, x2, y2: port positions [m] (from corner origin)
    m_max, n_max: max mode indices
    Returns: Z(f) complex array
    """
    freq = np.asarray(freq, dtype=float)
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
