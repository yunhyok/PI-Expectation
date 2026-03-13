"""Substrate shape (circle/rect), area/dimension calculations."""

import numpy as np


def substrate_dimensions(shape: str, **kwargs) -> tuple[float, float, float]:
    """
    Returns (W_eff, L_eff, area) in [m].
    shape: 'circle' or 'rectangle'
    kwargs: diameter [mm] or width/length [mm]
    """
    if shape == 'circle':
        D = kwargs['diameter'] * 1e-3
        area = np.pi * (D / 2) ** 2
        side = D * np.sqrt(np.pi / 4)  # equivalent rectangle
        return side, side, area
    elif shape == 'rectangle':
        W = kwargs['width'] * 1e-3
        L = kwargs['length'] * 1e-3
        return W, L, W * L
    else:
        raise ValueError(f"Unknown substrate shape: {shape}")


def effective_radius(area: float) -> float:
    """Effective plane radius from area [m^2]. Returns radius [m]."""
    return np.sqrt(area / np.pi)
