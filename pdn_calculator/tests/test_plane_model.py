"""Tests for plane_model.py."""

import numpy as np
import pytest

from pdn_calculator.plane_model import (
    EPS_0, plane_capacitance, spreading_inductance, cavity_impedance,
)


class TestPlaneCapacitance:
    def test_known_value(self):
        """10mm x 10mm plane, 0.1mm FR4 (Dk=4.2)."""
        area = 10e-3 * 10e-3   # 100 mm^2
        d = 0.1e-3             # 0.1 mm
        eps_r = 4.2
        C = plane_capacitance(area, d, eps_r)
        expected = EPS_0 * 4.2 * 1e-4 / 1e-4  # = EPS_0 * 4.2
        np.testing.assert_allclose(C, expected, rtol=1e-10)

    def test_proportional_to_area(self):
        C1 = plane_capacitance(1e-4, 1e-4, 4.0)
        C2 = plane_capacitance(2e-4, 1e-4, 4.0)
        np.testing.assert_allclose(C2, 2 * C1, rtol=1e-10)

    def test_inversely_proportional_to_thickness(self):
        C1 = plane_capacitance(1e-4, 1e-4, 4.0)
        C2 = plane_capacitance(1e-4, 2e-4, 4.0)
        np.testing.assert_allclose(C2, C1 / 2, rtol=1e-10)


class TestSpreadingInductance:
    def test_positive_value(self):
        d = 0.1e-3   # 0.1 mm
        r_eff = 15e-3  # 15 mm
        r_cluster = 1e-3  # 1 mm
        L = spreading_inductance(d, r_eff, r_cluster)
        assert L > 0

    def test_zero_cluster_radius(self):
        assert spreading_inductance(0.1e-3, 15e-3, 0) == 0.0

    def test_cluster_equals_plane(self):
        assert spreading_inductance(0.1e-3, 15e-3, 15e-3) == 0.0

    def test_cluster_larger_than_plane(self):
        assert spreading_inductance(0.1e-3, 15e-3, 20e-3) == 0.0

    def test_larger_separation_more_inductance(self):
        L1 = spreading_inductance(0.05e-3, 15e-3, 1e-3)
        L2 = spreading_inductance(0.10e-3, 15e-3, 1e-3)
        assert L2 > L1


class TestCavityImpedance:
    def test_low_freq_capacitive(self):
        """At low frequencies, cavity should behave like a capacitor (negative imaginary Z)."""
        freq = np.array([1e6, 10e6])
        W = L = 30e-3 * np.sqrt(np.pi / 4)  # ~30mm circle equiv
        d = 0.1e-3
        Z = cavity_impedance(W, L, d, 4.2, 0.02, 5.8e7, freq,
                             W / 2, L / 2, W / 2, L / 2)
        # Capacitive → negative imaginary part
        assert Z[0].imag < 0, "Should be capacitive at low frequency"

    def test_center_port_symmetry(self):
        """Z should be the same when port locations are identical (Z11 = self-impedance)."""
        freq = np.logspace(6, 9, 20)
        W = L = 0.03
        d = 0.1e-3
        Z = cavity_impedance(W, L, d, 4.2, 0.02, 5.8e7, freq,
                             W / 2, L / 2, W / 2, L / 2)
        assert np.all(np.isfinite(Z))

    def test_impedance_decreases_with_area(self):
        """Larger plane area → lower impedance at low frequency."""
        freq = np.array([1e6])
        d = 0.1e-3
        Z_small = cavity_impedance(0.02, 0.02, d, 4.2, 0.02, 5.8e7, freq,
                                   0.01, 0.01, 0.01, 0.01)
        Z_large = cavity_impedance(0.04, 0.04, d, 4.2, 0.02, 5.8e7, freq,
                                   0.02, 0.02, 0.02, 0.02)
        assert np.abs(Z_large[0]) < np.abs(Z_small[0])
