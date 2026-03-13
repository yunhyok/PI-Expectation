"""Tests for via_model.py."""

import numpy as np
import pytest

from pdn_calculator.via_model import (
    MU_0, via_inductance, via_resistance, parallel_via_impedance,
)


class TestViaInductance:
    def test_known_value(self):
        """Typical MLO via: h=0.2mm, r=0.04mm."""
        h = 0.2e-3   # 0.2 mm
        r = 0.04e-3  # 0.04 mm radius (0.08 mm hole diameter)
        L = via_inductance(h, r)
        # Should be in the range of ~50-200 pH for typical vias
        assert 10e-12 < L < 500e-12, f"L={L} out of expected range"

    def test_taller_via_more_inductance(self):
        r = 0.04e-3
        L_short = via_inductance(0.1e-3, r)
        L_tall = via_inductance(0.5e-3, r)
        assert L_tall > L_short

    def test_wider_hole_less_inductance(self):
        h = 0.2e-3
        L_narrow = via_inductance(h, 0.03e-3)
        L_wide = via_inductance(h, 0.10e-3)
        assert L_narrow > L_wide

    def test_zero_height_raises(self):
        with pytest.raises(ValueError):
            via_inductance(0, 0.04e-3)

    def test_zero_radius_raises(self):
        with pytest.raises(ValueError):
            via_inductance(0.2e-3, 0)

    def test_negative_height_raises(self):
        with pytest.raises(ValueError):
            via_inductance(-0.1e-3, 0.04e-3)


class TestViaResistance:
    def test_increases_with_frequency(self):
        """Skin effect should increase resistance at higher frequencies."""
        h = 0.2e-3
        r = 0.04e-3
        conductivity = 5.8e7  # Copper
        freq = np.array([1e6, 100e6, 1e9])
        R = via_resistance(h, r, 0, conductivity, freq)
        assert R[1] > R[0], "R should increase with frequency"
        assert R[2] > R[1], "R should increase with frequency"

    def test_positive_resistance(self):
        freq = np.logspace(6, 9, 10)
        R = via_resistance(0.2e-3, 0.04e-3, 0, 5.8e7, freq)
        assert np.all(R > 0)

    def test_dc_like_at_low_freq(self):
        """At very low frequency, skin depth > wall thickness → DC resistance."""
        h = 0.2e-3
        r = 0.04e-3
        cond = 5.8e7
        freq = np.array([1e3])  # Very low
        R = via_resistance(h, r, 0, cond, freq)
        # DC resistance: h / (cond * pi * r^2)
        R_dc = h / (cond * np.pi * r ** 2)
        np.testing.assert_allclose(R[0], R_dc, rtol=0.01)


class TestParallelViaImpedance:
    def test_n_vias_divides_impedance(self):
        freq = np.logspace(6, 9, 50)
        Z1 = parallel_via_impedance(1, 0.2e-3, 0.04e-3, 5.8e7, freq)
        Z4 = parallel_via_impedance(4, 0.2e-3, 0.04e-3, 5.8e7, freq)
        np.testing.assert_allclose(np.abs(Z4), np.abs(Z1) / 4, rtol=1e-10)

    def test_fractional_vias(self):
        freq = np.logspace(6, 9, 10)
        Z = parallel_via_impedance(2.5, 0.2e-3, 0.04e-3, 5.8e7, freq)
        assert np.all(np.isfinite(Z))

    def test_inductive_at_high_freq(self):
        """Impedance should be dominated by inductance at high frequency."""
        freq = np.array([1e9])
        Z = parallel_via_impedance(1, 0.2e-3, 0.04e-3, 5.8e7, freq)
        # Imaginary part should dominate
        assert np.abs(Z[0].imag) > np.abs(Z[0].real)

    def test_zero_vias_returns_inf(self):
        freq = np.array([1e6])
        Z = parallel_via_impedance(0, 0.2e-3, 0.04e-3, 5.8e7, freq)
        assert np.isinf(np.abs(Z[0]))
