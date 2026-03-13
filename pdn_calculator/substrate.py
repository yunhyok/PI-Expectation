"""Substrate shape (circle/rect), area/dimension calculations."""

import numpy as np


def substrate_dimensions(shape: str, **kwargs) -> tuple[float, float, float]:
    """
    Compute effective substrate dimensions.

    Parameters
    ----------
    shape : str
        'circle' or 'rectangle'.
    **kwargs
        For circle: diameter [mm] (must be > 0).
        For rectangle: width [mm], length [mm] (both must be > 0).

    Returns
    -------
    tuple[float, float, float]
        (W_eff, L_eff, area) in [m, m, m^2].
    """
    if shape == 'circle':
        D_mm = kwargs['diameter']
        if D_mm <= 0:
            raise ValueError(f"substrate_dimensions: diameter={D_mm} mm must be > 0")
        D = D_mm * 1e-3
        area = np.pi * (D / 2) ** 2
        side = D * np.sqrt(np.pi / 4)  # equivalent rectangle
        return side, side, area
    elif shape == 'rectangle':
        W_mm = kwargs['width']
        L_mm = kwargs['length']
        if W_mm <= 0 or L_mm <= 0:
            raise ValueError(f"substrate_dimensions: width={W_mm} mm and length={L_mm} mm must be > 0")
        W = W_mm * 1e-3
        L = L_mm * 1e-3
        return W, L, W * L
    else:
        raise ValueError(f"Unknown substrate shape: {shape}")


def effective_radius(area: float) -> float:
    """
    Effective plane radius from area.

    Parameters
    ----------
    area : float
        Plane area [m^2]. Must be > 0.

    Returns
    -------
    float
        Effective radius [m].
    """
    if area <= 0:
        raise ValueError(f"effective_radius: area={area} must be > 0")
    return np.sqrt(area / np.pi)
