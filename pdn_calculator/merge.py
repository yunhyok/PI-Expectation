"""MLO+PCB cascade, combined Z11.

Connects MLO 2-port and PCB 2-port via LGA interconnect using ABCD matrix cascade.
"""

import numpy as np


def z_to_abcd(z: np.ndarray) -> np.ndarray:
    """
    Convert 2-port Z-matrix to ABCD matrix.
    z: shape (n_freq, 2, 2)
    Returns: ABCD shape (n_freq, 2, 2)

    ABCD = [[Z11/Z21, det(Z)/Z21],
            [1/Z21,   Z22/Z21]]
    """
    n_freq = z.shape[0]
    abcd = np.zeros((n_freq, 2, 2), dtype=complex)

    z11 = z[:, 0, 0]
    z12 = z[:, 0, 1]
    z21 = z[:, 1, 0]
    z22 = z[:, 1, 1]
    det_z = z11 * z22 - z12 * z21

    abcd[:, 0, 0] = z11 / z21
    abcd[:, 0, 1] = det_z / z21
    abcd[:, 1, 0] = 1.0 / z21
    abcd[:, 1, 1] = z22 / z21

    return abcd


def abcd_to_z(abcd: np.ndarray) -> np.ndarray:
    """
    Convert ABCD matrix to 2-port Z-matrix.
    abcd: shape (n_freq, 2, 2)
    Returns: z shape (n_freq, 2, 2)

    Z = [[A/C, (AD-BC)/C],
         [1/C, D/C]]
    """
    n_freq = abcd.shape[0]
    z = np.zeros((n_freq, 2, 2), dtype=complex)

    A = abcd[:, 0, 0]
    B = abcd[:, 0, 1]
    C = abcd[:, 1, 0]
    D = abcd[:, 1, 1]

    z[:, 0, 0] = A / C
    z[:, 0, 1] = (A * D - B * C) / C
    z[:, 1, 0] = 1.0 / C
    z[:, 1, 1] = D / C

    return z


def series_impedance_abcd(z_series: np.ndarray) -> np.ndarray:
    """
    ABCD matrix for a series impedance element.
    z_series: shape (n_freq,)
    Returns: ABCD shape (n_freq, 2, 2)

    ABCD = [[1, Z],
            [0, 1]]
    """
    n_freq = len(z_series)
    abcd = np.zeros((n_freq, 2, 2), dtype=complex)
    abcd[:, 0, 0] = 1.0
    abcd[:, 0, 1] = z_series
    abcd[:, 1, 0] = 0.0
    abcd[:, 1, 1] = 1.0
    return abcd


def cascade_abcd(abcd_list: list[np.ndarray]) -> np.ndarray:
    """
    Cascade multiple ABCD matrices by multiplication.
    Each element has shape (n_freq, 2, 2).
    Returns: product ABCD shape (n_freq, 2, 2)
    """
    result = abcd_list[0].copy()
    for abcd in abcd_list[1:]:
        # Matrix multiply at each frequency
        result = np.einsum('fij,fjk->fik', result, abcd)
    return result


def merge_mlo_pcb(z_mlo_2port: np.ndarray, z_pcb_2port: np.ndarray,
                  z_lga: np.ndarray, freq: np.ndarray) -> np.ndarray:
    """
    Cascade MLO and PCB 2-port networks via LGA interconnect.

    z_mlo_2port: shape (n_freq, 2, 2) — MLO Z-matrix
        port1=device, port2=LGA
    z_pcb_2port: shape (n_freq, 2, 2) — PCB Z-matrix
        port1=LGA, port2=tester
    z_lga: shape (n_freq,) — LGA ball impedance (series element)
    freq: frequency array [Hz]

    Returns: Z11 from device side [shape (n_freq,)]
    """
    # Convert to ABCD
    abcd_mlo = z_to_abcd(z_mlo_2port)
    abcd_lga = series_impedance_abcd(z_lga)
    abcd_pcb = z_to_abcd(z_pcb_2port)

    # Cascade: MLO -> LGA -> PCB
    abcd_total = cascade_abcd([abcd_mlo, abcd_lga, abcd_pcb])

    # Convert back to Z and return Z11
    z_total = abcd_to_z(abcd_total)
    return z_total[:, 0, 0]
