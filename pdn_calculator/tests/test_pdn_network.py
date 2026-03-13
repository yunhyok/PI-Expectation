"""Tests for pdn_network.py."""

import numpy as np
import pytest

from pdn_calculator.pdn_network import solve_z11, solve_z_2port, z_to_s11


class TestSolveZ11:
    def test_single_impedance(self):
        """Single element between port nodes → Z11 = that element."""
        freq = np.array([1e6, 100e6, 1e9])
        Z_elem = np.array([10 + 1j, 0.1 + 10j, 0.01 + 100j])
        elements = [(0, 1, Z_elem)]
        Z11 = solve_z11(freq, elements, port_nodes=(0, 1))
        np.testing.assert_allclose(Z11, Z_elem, rtol=1e-10)

    def test_two_parallel_elements(self):
        """Two elements in parallel between same nodes."""
        freq = np.array([1e6])
        Z1 = np.array([100 + 0j])
        Z2 = np.array([100 + 0j])
        elements = [(0, 1, Z1), (0, 1, Z2)]
        Z11 = solve_z11(freq, elements, port_nodes=(0, 1))
        # Parallel: 1/Z = 1/Z1 + 1/Z2 → Z = 50
        np.testing.assert_allclose(Z11, [50 + 0j], rtol=1e-10)

    def test_series_elements(self):
        """Two elements in series: node0--(Z1)--node2--(Z2)--node1."""
        freq = np.array([1e6])
        Z1 = np.array([30 + 0j])
        Z2 = np.array([70 + 0j])
        elements = [(0, 2, Z1), (2, 1, Z2)]
        Z11 = solve_z11(freq, elements, port_nodes=(0, 1))
        np.testing.assert_allclose(Z11, [100 + 0j], rtol=1e-10)

    def test_pi_network(self):
        """Pi network: shunt-series-shunt."""
        freq = np.array([1e6])
        # Node 0 = port+, Node 1 = GND
        # Shunt 1: 0-1 = 100 ohm
        # Series: 0-2 = 50 ohm
        # Shunt 2: 2-1 = 100 ohm
        Z_shunt = np.array([100 + 0j])
        Z_series = np.array([50 + 0j])
        elements = [
            (0, 1, Z_shunt),
            (0, 2, Z_series),
            (2, 1, Z_shunt),
        ]
        Z11 = solve_z11(freq, elements, port_nodes=(0, 1))
        # Z11 = Z_shunt1 || (Z_series + Z_shunt2)
        # = 100 || (50 + 100) = 100 || 150 = 60
        expected = 1.0 / (1.0 / 100 + 1.0 / 150)
        np.testing.assert_allclose(Z11.real, [expected], rtol=1e-10)


class TestSolveZ2Port:
    def test_series_element_2port(self):
        """Two shunt elements + series path → well-defined 2-port."""
        freq = np.array([1e6])
        Z_shunt = np.array([100 + 0j])
        Z_series = np.array([50 + 0j])
        # node0 = port1+, node2 = port2+, node1 = GND
        # Shunt at port1: 0-1, Series: 0-2, Shunt at port2: 2-1
        elements = [
            (0, 1, Z_shunt),
            (0, 2, Z_series),
            (2, 1, Z_shunt),
        ]
        Z = solve_z_2port(freq, elements,
                          port1_nodes=(0, 1), port2_nodes=(2, 1),
                          gnd_node=1)
        assert Z.shape == (1, 2, 2)
        # Z11 should equal Z_shunt || (Z_series + Z_shunt)
        expected_z11 = 1.0 / (1.0 / 100 + 1.0 / 150)
        np.testing.assert_allclose(Z[0, 0, 0].real, expected_z11, rtol=1e-10)
        # Z matrix should be finite
        assert np.all(np.isfinite(Z))


class TestZToS11:
    def test_matched(self):
        """Z = Z0 → S11 = 0."""
        z11 = np.array([1.0 + 0j])
        s11 = z_to_s11(z11, z0=1.0)
        np.testing.assert_allclose(np.abs(s11), [0.0], atol=1e-15)

    def test_open(self):
        """Z → inf → S11 → 1."""
        z11 = np.array([1e15 + 0j])
        s11 = z_to_s11(z11, z0=1.0)
        np.testing.assert_allclose(np.abs(s11), [1.0], atol=1e-10)

    def test_short(self):
        """Z = 0 → S11 = -1."""
        z11 = np.array([0.0 + 0j])
        s11 = z_to_s11(z11, z0=1.0)
        np.testing.assert_allclose(s11, [-1.0 + 0j], atol=1e-15)
