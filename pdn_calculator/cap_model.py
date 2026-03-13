"""SPICE netlist parser + S2P reader for capacitor models."""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np

try:
    import skrf
    HAS_SKRF = True
except ImportError:
    HAS_SKRF = False


# SPICE value multiplier suffixes
_SPICE_MULTIPLIERS = {
    'T': 1e12, 'G': 1e9, 'MEG': 1e6, 'K': 1e3,
    'M': 1e-3, 'MIL': 25.4e-6,
    'U': 1e-6, 'N': 1e-9, 'P': 1e-12, 'F': 1e-15,
}


def _parse_spice_value(s: str) -> float:
    """Parse a SPICE value string like '100p', '1.5nF', '10K'."""
    s = s.strip().upper()
    # Strip trailing unit characters (F for Farad, H for Henry, OHM/OHMS)
    for unit_suffix in ('OHMS', 'OHM'):
        if s.endswith(unit_suffix) and len(s) > len(unit_suffix):
            s = s[:-len(unit_suffix)]
            break
    else:
        # Strip single trailing unit letter (F, H) if preceded by a multiplier or digit
        if len(s) > 1 and s[-1] in ('F', 'H') and s[-2].isdigit():
            s = s[:-1]
        elif len(s) > 2 and s[-1] in ('F', 'H') and s[-2].isalpha():
            s = s[:-1]
    # Try direct float first
    try:
        return float(s)
    except ValueError:
        pass
    # Try with suffix
    for suffix, mult in sorted(_SPICE_MULTIPLIERS.items(), key=lambda x: -len(x[0])):
        if s.endswith(suffix):
            num_part = s[:-len(suffix)]
            if num_part:
                try:
                    return float(num_part) * mult
                except ValueError:
                    pass
        # Also try suffix in middle (e.g., "10N" for 10e-9)
        idx = s.find(suffix)
        if idx > 0 and idx < len(s) - len(suffix):
            try:
                num = float(s[:idx])
                frac = s[idx + len(suffix):]
                if frac:
                    return float(f"{num}.{frac}") * mult
                return num * mult
            except ValueError:
                pass
    raise ValueError(f"Cannot parse SPICE value: {s}")


@dataclass
class SpiceElement:
    type: str       # 'R', 'L', or 'C'
    value: float    # in SI units (ohm, H, F)
    nodes: tuple[str, str]


@dataclass
class SpiceSubckt:
    name: str
    ports: list[str]
    elements: list[SpiceElement]
    capacitance: Optional[float] = None  # primary C value if identifiable


def parse_spice_subckt(filepath: str | Path) -> SpiceSubckt:
    """
    Parse simple SPICE .SUBCKT for R, L, C elements.
    Raises ValueError for unsupported constructs.
    """
    filepath = Path(filepath)
    lines = filepath.read_text(encoding='utf-8-sig').splitlines()

    subckt_name = None
    ports = []
    elements = []
    in_subckt = False

    for line in lines:
        line = line.strip()
        if not line or line.startswith('*'):
            continue

        upper = line.upper()

        if upper.startswith('.SUBCKT'):
            parts = line.split()
            subckt_name = parts[1]
            ports = parts[2:]
            in_subckt = True
            continue

        if upper.startswith('.ENDS'):
            break

        if not in_subckt:
            continue

        # Parse element line
        parts = line.split()
        if not parts:
            continue

        elem_type = parts[0][0].upper()
        if elem_type in ('R', 'L', 'C') and len(parts) >= 4:
            node1 = parts[1]
            node2 = parts[2]
            value = _parse_spice_value(parts[3])
            elements.append(SpiceElement(
                type=elem_type, value=value, nodes=(node1, node2)
            ))
        elif elem_type in ('R', 'L', 'C'):
            raise ValueError(f"Malformed {elem_type} element: {line}")
        elif upper.startswith('.') or upper.startswith('X'):
            raise ValueError(f"Unsupported SPICE construct: {line}")

    if subckt_name is None:
        raise ValueError("No .SUBCKT found in file")

    # Try to identify primary capacitance
    cap_value = None
    for elem in elements:
        if elem.type == 'C':
            cap_value = elem.value
            break

    return SpiceSubckt(
        name=subckt_name, ports=ports, elements=elements,
        capacitance=cap_value,
    )


def spice_to_impedance(elements: list[SpiceElement], freq: np.ndarray) -> np.ndarray:
    """
    Build series RLC impedance from parsed elements.
    Assumes all elements are in series between port pins.
    Returns: Z(f) complex array
    """
    freq = np.asarray(freq, dtype=float)
    omega = 2 * np.pi * freq
    Z = np.zeros(len(freq), dtype=complex)

    for elem in elements:
        if elem.type == 'R':
            Z += elem.value
        elif elem.type == 'L':
            Z += 1j * omega * elem.value
        elif elem.type == 'C':
            Z += 1.0 / (1j * omega * elem.value)

    return Z


def s2p_to_impedance(filepath: str | Path, freq_target: np.ndarray) -> np.ndarray:
    """
    Read 2-port Touchstone, convert to 1-port Z (port 2 shorted).
    Uses scikit-rf for reading and interpolation.
    Z_1port = Z11 - Z12*Z21/Z22
    """
    if not HAS_SKRF:
        raise ImportError("scikit-rf is required for S2P file reading")

    filepath = str(filepath)
    ntwk = skrf.Network(filepath)

    # Convert to Z-parameters
    z = ntwk.z
    z11 = z[:, 0, 0]
    z12 = z[:, 0, 1]
    z21 = z[:, 1, 0]
    z22 = z[:, 1, 1]
    z_1port = z11 - (z12 * z21) / z22

    # Interpolate to target frequency grid
    freq_orig = ntwk.f  # Hz

    # Warn if target frequencies extend beyond S2P data range
    f_min_s2p, f_max_s2p = freq_orig[0], freq_orig[-1]
    f_min_target, f_max_target = freq_target.min(), freq_target.max()
    if f_min_target < f_min_s2p * 0.99 or f_max_target > f_max_s2p * 1.01:
        import warnings
        warnings.warn(
            f"S2P data covers {f_min_s2p:.4g}–{f_max_s2p:.4g} Hz, but target "
            f"range is {f_min_target:.4g}–{f_max_target:.4g} Hz. "
            f"Extrapolated values may be inaccurate.",
            stacklevel=2,
        )

    z_real_interp = np.interp(freq_target, freq_orig, z_1port.real)
    z_imag_interp = np.interp(freq_target, freq_orig, z_1port.imag)

    return z_real_interp + 1j * z_imag_interp
