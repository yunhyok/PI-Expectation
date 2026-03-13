"""Tests for pdn_network.py."""

import numpy as np
import pytest

from pdn_calculator.pdn_network import solve_z11, solve_z_2port, solve_z_2port_diff, z_to_s11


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


class TestSolveZ2PortDiff:
    def test_single_series_element(self):
        """Single element between differential ports → Z11 = Z22 = Z12 = Z."""
        freq = np.array([1e6])
        Z_elem = np.array([50 + 0j])
        # Port 1: (0, 1), Port 2: (2, 1)
        # Element 0→2 with shunt elements to ground (node 1)
        Z_shunt = np.array([200 + 0j])
        elements = [
            (0, 1, Z_shunt),  # port1 shunt
            (0, 2, Z_elem),   # series between ports
            (2, 1, Z_shunt),  # port2 shunt
        ]
        Z = solve_z_2port_diff(freq, elements,
                               port1_nodes=(0, 1), port2_nodes=(2, 1))
        assert Z.shape == (1, 2, 2)
        assert np.all(np.isfinite(Z))
        # Z11 should be Z_shunt || (Z_elem + Z_shunt)
        expected_z11 = 1.0 / (1.0 / 200 + 1.0 / 250)
        np.testing.assert_allclose(Z[0, 0, 0].real, expected_z11, rtol=1e-10)

    def test_differential_ports(self):
        """Test with truly differential ports (different negative nodes)."""
        freq = np.array([1e6])
        # Node 0: port1+, Node 1: plane1, Node 2: plane2,
        # Node 3: port1-, Node 4: port2+, Node 5: port2-
        Z_via = np.array([10 + 0j])
        Z_plane = np.array([100 + 0j])
        elements = [
            (0, 1, Z_via),    # port1+ to plane1
            (2, 3, Z_via),    # plane2 to port1-
            (1, 2, Z_plane),  # plane1 to plane2
            (1, 4, Z_via),    # plane1 to port2+
            (2, 5, Z_via),    # plane2 to port2-
        ]
        Z = solve_z_2port_diff(freq, elements,
                               port1_nodes=(0, 3), port2_nodes=(4, 5))
        assert Z.shape == (1, 2, 2)
        assert np.all(np.isfinite(Z))
        # Z11 should be: Z_via(0→1) + Z_plane(1→2) + Z_via(2→3) = 10+100+10 = 120
        np.testing.assert_allclose(Z[0, 0, 0].real, 120.0, rtol=1e-10)
        # Z22 should be: Z_via(4→1) + Z_plane(1→2) + Z_via(2→5) = 10+100+10 = 120
        np.testing.assert_allclose(Z[0, 1, 1].real, 120.0, rtol=1e-10)
        # Reciprocity: Z12 = Z21
        np.testing.assert_allclose(Z[0, 0, 1], Z[0, 1, 0], rtol=1e-10)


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
