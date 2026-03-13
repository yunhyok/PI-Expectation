"""Circuit topology, Y-matrix construction, AC solve.

Uses Modified Nodal Analysis (MNA).
Ref: Ho, Ruehli, Brennan, IEEE Trans. CAS, 1975.
"""

import warnings

import numpy as np

# Condition number threshold for Y-matrix ill-conditioning warning
COND_THRESHOLD = 1e14


def _check_condition(Y_red: np.ndarray, freq_val: float) -> None:
    """Warn if Y-matrix is ill-conditioned at a given frequency."""
    cond = np.linalg.cond(Y_red)
    if cond > COND_THRESHOLD:
        warnings.warn(
            f"Y-matrix ill-conditioned at f={freq_val:.4g} Hz (cond={cond:.2e}). "
            f"Results may be inaccurate.",
            stacklevel=3,
        )


def solve_z11(freq: np.ndarray, elements: list[tuple[int, int, np.ndarray]],
              port_nodes: tuple[int, int]) -> np.ndarray:
    """
    Build Y-matrix at each frequency, solve for Z11.

    elements: list of (node_i, node_j, Z_array) tuples
        Z_array has shape (n_freq,) — complex impedance at each frequency
    port_nodes: (positive_node, negative_node) for Z11
        negative_node is the GND reference and will be eliminated

    Returns: Z11(f) complex array of shape (n_freq,)
    """
    freq = np.asarray(freq, dtype=float)
    n_freq = len(freq)
    n_nodes = max(max(e[0], e[1]) for e in elements) + 1
    Z11 = np.zeros(n_freq, dtype=complex)

    gnd = port_nodes[1]
    mask = [i for i in range(n_nodes) if i != gnd]
    port_idx = mask.index(port_nodes[0])
    n_red = len(mask)

    for fi in range(n_freq):
        Y = np.zeros((n_nodes, n_nodes), dtype=complex)
        for (ni, nj, Z_arr) in elements:
            if Z_arr[fi] == 0:
                continue
            y = 1.0 / Z_arr[fi]
            Y[ni, ni] += y
            Y[nj, nj] += y
            Y[ni, nj] -= y
            Y[nj, ni] -= y

        # Reduce: remove GND node row/col
        Y_red = Y[np.ix_(mask, mask)]
        _check_condition(Y_red, freq[fi])

        # Solve for Z11: need the (port_idx, port_idx) element of Y_red^{-1}
        rhs = np.zeros(n_red, dtype=complex)
        rhs[port_idx] = 1.0
        x = np.linalg.solve(Y_red, rhs)
        Z11[fi] = x[port_idx]

    return Z11


def solve_z_2port(freq: np.ndarray, elements: list[tuple[int, int, np.ndarray]],
                  port1_nodes: tuple[int, int],
                  port2_nodes: tuple[int, int],
                  gnd_node: int) -> np.ndarray:
    """
    Build Y-matrix at each frequency, solve for 2-port Z-matrix.

    port1_nodes: (positive, negative) for port 1
    port2_nodes: (positive, negative) for port 2
    gnd_node: GND reference node (eliminated from matrix)

    Returns: Z-matrix of shape (n_freq, 2, 2)
    """
    freq = np.asarray(freq, dtype=float)
    n_freq = len(freq)
    n_nodes = max(max(e[0], e[1]) for e in elements) + 1
    Z = np.zeros((n_freq, 2, 2), dtype=complex)

    mask = [i for i in range(n_nodes) if i != gnd_node]
    n_red = len(mask)

    # Port node indices in reduced matrix
    p1_pos = mask.index(port1_nodes[0])
    p2_pos = mask.index(port2_nodes[0])
    port_indices = [p1_pos, p2_pos]

    for fi in range(n_freq):
        Y = np.zeros((n_nodes, n_nodes), dtype=complex)
        for (ni, nj, Z_arr) in elements:
            if Z_arr[fi] == 0:
                continue
            y = 1.0 / Z_arr[fi]
            Y[ni, ni] += y
            Y[nj, nj] += y
            Y[ni, nj] -= y
            Y[nj, ni] -= y

        Y_red = Y[np.ix_(mask, mask)]
        _check_condition(Y_red, freq[fi])

        # Solve for columns corresponding to port nodes
        for col_idx, pi in enumerate(port_indices):
            rhs = np.zeros(n_red, dtype=complex)
            rhs[pi] = 1.0
            x = np.linalg.solve(Y_red, rhs)
            for row_idx, pj in enumerate(port_indices):
                Z[fi, row_idx, col_idx] = x[pj]

    return Z


def solve_z_2port_diff(freq: np.ndarray, elements: list[tuple[int, int, np.ndarray]],
                       port1_nodes: tuple[int, int],
                       port2_nodes: tuple[int, int]) -> np.ndarray:
    """
    Build Y-matrix, solve for 2-port Z-matrix with differential port definitions.

    port1_nodes: (positive, negative) for port 1
    port2_nodes: (positive, negative) for port 2

    Uses port1_nodes[1] as voltage reference (eliminated from Y-matrix).
    Port currents are injected differentially: +1A at port+ and -1A at port-.
    Port voltages are measured differentially: V(port+) - V(port-).

    Returns: Z-matrix of shape (n_freq, 2, 2)
    """
    freq = np.asarray(freq, dtype=float)
    n_freq = len(freq)
    n_nodes = max(max(e[0], e[1]) for e in elements) + 1
    Z = np.zeros((n_freq, 2, 2), dtype=complex)

    ref_node = port1_nodes[1]
    mask = [i for i in range(n_nodes) if i != ref_node]
    n_red = len(mask)

    ports = [port1_nodes, port2_nodes]

    for fi in range(n_freq):
        Y = np.zeros((n_nodes, n_nodes), dtype=complex)
        for (ni, nj, Z_arr) in elements:
            if Z_arr[fi] == 0:
                continue
            y = 1.0 / Z_arr[fi]
            Y[ni, ni] += y
            Y[nj, nj] += y
            Y[ni, nj] -= y
            Y[nj, ni] -= y

        Y_red = Y[np.ix_(mask, mask)]
        _check_condition(Y_red, freq[fi])

        for col, (p_pos, p_neg) in enumerate(ports):
            rhs = np.zeros(n_red, dtype=complex)
            if p_pos != ref_node:
                rhs[mask.index(p_pos)] += 1.0
            if p_neg != ref_node:
                rhs[mask.index(p_neg)] -= 1.0

            v = np.linalg.solve(Y_red, rhs)

            for row, (q_pos, q_neg) in enumerate(ports):
                v_pos = v[mask.index(q_pos)] if q_pos != ref_node else 0.0
                v_neg = v[mask.index(q_neg)] if q_neg != ref_node else 0.0
                Z[fi, row, col] = v_pos - v_neg

    return Z


def z_to_s11(z11: np.ndarray, z0: float = 1.0) -> np.ndarray:
    """Convert Z11 to S11 reflection coefficient with given Z0 (default 1 ohm)."""
    return (z11 - z0) / (z11 + z0)
