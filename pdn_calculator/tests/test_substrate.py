"""Tests for substrate.py."""

import numpy as np
import pytest

from pdn_calculator.substrate import substrate_dimensions, effective_radius


class TestSubstrateDimensions:
    def test_circle(self):
        W, L, area = substrate_dimensions('circle', diameter=35.0)
        D = 35e-3
        expected_area = np.pi * (D / 2) ** 2
        np.testing.assert_allclose(area, expected_area, rtol=1e-10)
        np.testing.assert_allclose(W, L, rtol=1e-10)
        # Equivalent rectangle area should equal circle area
        np.testing.assert_allclose(W * L, area, rtol=0.01)

    def test_rectangle(self):
        W, L, area = substrate_dimensions('rectangle', width=40.0, length=50.0)
        np.testing.assert_allclose(W, 0.040, rtol=1e-10)
        np.testing.assert_allclose(L, 0.050, rtol=1e-10)
        np.testing.assert_allclose(area, 0.002, rtol=1e-10)

    def test_unknown_shape_raises(self):
        with pytest.raises(ValueError):
            substrate_dimensions('hexagon', diameter=10.0)


class TestEffectiveRadius:
    def test_from_area(self):
        area = np.pi * (0.015) ** 2  # r=15mm
        r = effective_radius(area)
        np.testing.assert_allclose(r, 0.015, rtol=1e-10)
