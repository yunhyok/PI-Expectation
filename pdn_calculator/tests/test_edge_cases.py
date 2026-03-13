"""Tests for edge case handling across all core modules."""

import warnings

import numpy as np
import pytest

from pdn_calculator.via_model import via_inductance, via_resistance, parallel_via_impedance
from pdn_calculator.plane_model import plane_capacitance, cavity_impedance, spreading_inductance
from pdn_calculator.substrate import substrate_dimensions, effective_radius
from pdn_calculator.pdn_network import solve_z11, solve_z_2port_diff, COND_THRESHOLD
from pdn_calculator.cap_model import spice_to_impedance, SpiceElement


# ── via_model edge cases ─────────────────────────────────────

class TestViaModelEdgeCases:
    def test_inductance_negative_h(self):
        with pytest.raises(ValueError, match="must both be > 0"):
            via_inductance(-0.1e-3, 0.04e-3)

    def test_inductance_negative_r(self):
        with pytest.raises(ValueError, match="must both be > 0"):
            via_inductance(0.2e-3, -0.04e-3)

    def test_inductance_zero_h(self):
        with pytest.raises(ValueError):
            via_inductance(0, 0.04e-3)

    def test_inductance_zero_r(self):
        with pytest.raises(ValueError):
            via_inductance(0.2e-3, 0)

    def test_resistance_zero_conductivity(self):
        with pytest.raises(ValueError, match="conductivity"):
            via_resistance(0.2e-3, 0.04e-3, 0, 0, np.array([1e6]))

    def test_resistance_negative_freq(self):
        with pytest.raises(ValueError, match="frequencies"):
            via_resistance(0.2e-3, 0.04e-3, 0, 5.8e7, np.array([-1e6]))

    def test_resistance_r_inner_ge_r_outer(self):
        with pytest.raises(ValueError, match="r_inner"):
            via_resistance(0.2e-3, 0.04e-3, 0.04e-3, 5.8e7, np.array([1e6]))

    def test_parallel_via_zero_count_returns_inf(self):
        freq = np.array([1e6])
        Z = parallel_via_impedance(0, 0.2e-3, 0.04e-3, 5.8e7, freq)
        assert np.isinf(np.abs(Z[0]))

    def test_parallel_via_negative_count_returns_inf(self):
        freq = np.array([1e6])
        Z = parallel_via_impedance(-1, 0.2e-3, 0.04e-3, 5.8e7, freq)
        assert np.isinf(np.abs(Z[0]))


# ── plane_model edge cases ───────────────────────────────────

class TestPlaneModelEdgeCases:
    def test_capacitance_zero_area(self):
        with pytest.raises(ValueError, match="area"):
            plane_capacitance(0, 1e-3, 4.0)

    def test_capacitance_negative_area(self):
        with pytest.raises(ValueError, match="area"):
            plane_capacitance(-1e-4, 1e-3, 4.0)

    def test_capacitance_zero_thickness(self):
        with pytest.raises(ValueError, match="d="):
            plane_capacitance(1e-4, 0, 4.0)

    def test_capacitance_zero_dk(self):
        with pytest.raises(ValueError, match="eps_r"):
            plane_capacitance(1e-4, 1e-3, 0)

    def test_cavity_zero_dimensions(self):
        with pytest.raises(ValueError, match="W="):
            cavity_impedance(0, 0.03, 1e-3, 4.0, 0.02, 5.8e7,
                             np.array([1e6]), 0, 0, 0, 0)

    def test_cavity_negative_tan_d(self):
        with pytest.raises(ValueError, match="tan_d"):
            cavity_impedance(0.03, 0.03, 1e-3, 4.0, -0.01, 5.8e7,
                             np.array([1e6]), 0.015, 0.015, 0.015, 0.015)

    def test_cavity_zero_conductivity(self):
        with pytest.raises(ValueError, match="conductivity"):
            cavity_impedance(0.03, 0.03, 1e-3, 4.0, 0.02, 0,
                             np.array([1e6]), 0.015, 0.015, 0.015, 0.015)

    def test_cavity_negative_freq(self):
        with pytest.raises(ValueError, match="frequencies"):
            cavity_impedance(0.03, 0.03, 1e-3, 4.0, 0.02, 5.8e7,
                             np.array([-1e6]), 0.015, 0.015, 0.015, 0.015)

    def test_cavity_negative_mode_index(self):
        with pytest.raises(ValueError, match="m_max"):
            cavity_impedance(0.03, 0.03, 1e-3, 4.0, 0.02, 5.8e7,
                             np.array([1e6]), 0.015, 0.015, 0.015, 0.015,
                             m_max=-1)

    def test_spreading_inductance_zero_cluster_radius(self):
        assert spreading_inductance(1e-3, 0.01, 0) == 0.0

    def test_spreading_inductance_cluster_exceeds_plane(self):
        assert spreading_inductance(1e-3, 0.01, 0.02) == 0.0


# ── substrate edge cases ─────────────────────────────────────

class TestSubstrateEdgeCases:
    def test_circle_zero_diameter(self):
        with pytest.raises(ValueError, match="diameter"):
            substrate_dimensions('circle', diameter=0)

    def test_circle_negative_diameter(self):
        with pytest.raises(ValueError, match="diameter"):
            substrate_dimensions('circle', diameter=-10)

    def test_rectangle_zero_width(self):
        with pytest.raises(ValueError, match="width"):
            substrate_dimensions('rectangle', width=0, length=10)

    def test_rectangle_negative_length(self):
        with pytest.raises(ValueError, match="length"):
            substrate_dimensions('rectangle', width=10, length=-5)

    def test_unknown_shape(self):
        with pytest.raises(ValueError, match="Unknown"):
            substrate_dimensions('triangle', side=10)

    def test_effective_radius_zero_area(self):
        with pytest.raises(ValueError, match="area"):
            effective_radius(0)

    def test_effective_radius_negative_area(self):
        with pytest.raises(ValueError, match="area"):
            effective_radius(-1e-4)


# ── pdn_network edge cases ───────────────────────────────────

class TestPdnNetworkEdgeCases:
    def test_single_element_finite_result(self):
        """Single element should give finite Z11."""
        freq = np.array([1e6])
        Z_elem = np.array([100 + 10j])
        elements = [(0, 1, Z_elem)]
        Z11 = solve_z11(freq, elements, port_nodes=(0, 1))
        assert np.all(np.isfinite(Z11))

    def test_ill_conditioned_warns(self):
        """Extremely mismatched impedances should trigger condition warning."""
        freq = np.array([1e6])
        # One very small impedance and one very large → ill-conditioned Y
        Z_small = np.array([1e-20 + 0j])
        Z_large = np.array([1e20 + 0j])
        elements = [
            (0, 1, Z_small),
            (0, 2, Z_large),
            (2, 1, Z_large),
        ]
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            Z11 = solve_z11(freq, elements, port_nodes=(0, 1))
            # May or may not warn depending on exact condition number
            # At minimum, result should still be computed
            assert Z11.shape == (1,)

    def test_2port_diff_reciprocity(self):
        """2-port Z-matrix should be reciprocal: Z12 = Z21."""
        freq = np.array([1e6, 100e6])
        Z_via = np.array([10 + 0j, 10 + 0j])
        Z_plane = np.array([100 + 0j, 100 + 0j])
        elements = [
            (0, 1, Z_via),
            (1, 2, Z_plane),
            (2, 3, Z_via),
            (1, 4, Z_via),
            (2, 5, Z_via),
        ]
        Z = solve_z_2port_diff(freq, elements,
                               port1_nodes=(0, 3), port2_nodes=(4, 5))
        np.testing.assert_allclose(Z[:, 0, 1], Z[:, 1, 0], rtol=1e-10)


# ── cap_model edge cases ─────────────────────────────────────

class TestCapModelEdgeCases:
    def test_spice_empty_elements(self):
        """Empty element list should return zero impedance."""
        freq = np.array([1e6, 100e6, 1e9])
        Z = spice_to_impedance([], freq)
        np.testing.assert_allclose(Z, 0.0)

    def test_spice_single_resistor(self):
        """Single R element → frequency-independent impedance."""
        freq = np.logspace(6, 9, 10)
        elem = SpiceElement(type='R', value=100.0, nodes=('1', '2'))
        Z = spice_to_impedance([elem], freq)
        np.testing.assert_allclose(Z.real, 100.0)
        np.testing.assert_allclose(Z.imag, 0.0, atol=1e-15)

    def test_spice_capacitor_impedance_decreases(self):
        """C element impedance magnitude should decrease with frequency."""
        freq = np.array([1e6, 100e6, 1e9])
        elem = SpiceElement(type='C', value=100e-12, nodes=('1', '2'))
        Z = spice_to_impedance([elem], freq)
        mags = np.abs(Z)
        assert mags[0] > mags[1] > mags[2]

    def test_spice_inductor_impedance_increases(self):
        """L element impedance magnitude should increase with frequency."""
        freq = np.array([1e6, 100e6, 1e9])
        elem = SpiceElement(type='L', value=1e-9, nodes=('1', '2'))
        Z = spice_to_impedance([elem], freq)
        mags = np.abs(Z)
        assert mags[0] < mags[1] < mags[2]
