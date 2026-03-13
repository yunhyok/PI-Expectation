"""Tab 4: Simulation — Power net selection, freq range, calculate."""

from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox, QDoubleSpinBox, QGroupBox, QHBoxLayout, QLabel,
    QMessageBox, QProgressBar, QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

from ..via_model import via_inductance, via_resistance, parallel_via_impedance
from ..plane_model import plane_capacitance, cavity_impedance, spreading_inductance
from ..cap_model import parse_spice_subckt, spice_to_impedance, s2p_to_impedance
from ..pdn_network import solve_z11, solve_z_2port_diff, z_to_s11
from ..substrate import effective_radius
from ..stackup import find_gnd_return_layer
from ..merge import merge_mlo_pcb

# Solder (SAC305) conductivity [S/m]
SOLDER_CONDUCTIVITY = 7.0e6


class SimulationTab(QWidget):
    calculation_done = Signal(dict)

    def __init__(self, settings: dict, parent=None):
        super().__init__(parent)
        self.settings = settings
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        # ── Domain selector ──
        domain_group = QGroupBox("Domain")
        domain_lay = QHBoxLayout(domain_group)
        self.domain_combo = QComboBox()
        self.domain_combo.addItems(["MLO Only", "PCB Only", "MLO+PCB Merged"])
        domain_lay.addWidget(QLabel("Calculate:"))
        domain_lay.addWidget(self.domain_combo)
        domain_lay.addStretch()
        layout.addWidget(domain_group)

        # ── Power net selector ──
        pwr_group = QGroupBox("Power Net")
        pwr_lay = QHBoxLayout(pwr_group)
        self.pwr_net_combo = QComboBox()
        pwr_lay.addWidget(QLabel("Power Net:"))
        pwr_lay.addWidget(self.pwr_net_combo, 1)
        layout.addWidget(pwr_group)

        # ── Frequency ──
        freq_group = QGroupBox("Frequency Range")
        freq_lay = QHBoxLayout(freq_group)
        df = self.settings.get("default_freq", {})
        self.freq_start = QDoubleSpinBox()
        self.freq_start.setRange(0.001, 10000)
        self.freq_start.setValue(df.get("start_hz", 1e6) / 1e6)
        self.freq_start.setSuffix(" MHz")
        self.freq_start.setDecimals(3)
        self.freq_stop = QDoubleSpinBox()
        self.freq_stop.setRange(0.1, 100000)
        self.freq_stop.setValue(df.get("stop_hz", 1e9) / 1e6)
        self.freq_stop.setSuffix(" MHz")
        self.freq_stop.setDecimals(1)
        self.freq_points = QSpinBox()
        self.freq_points.setRange(10, 10001)
        self.freq_points.setValue(df.get("n_points", 201))
        freq_lay.addWidget(QLabel("Start:"))
        freq_lay.addWidget(self.freq_start)
        freq_lay.addWidget(QLabel("Stop:"))
        freq_lay.addWidget(self.freq_stop)
        freq_lay.addWidget(QLabel("Points:"))
        freq_lay.addWidget(self.freq_points)
        layout.addWidget(freq_group)

        # ── Calculate ──
        calc_lay = QHBoxLayout()
        self.btn_calculate = QPushButton("Calculate")
        self.btn_calculate.setMinimumHeight(40)
        self.btn_calculate.setStyleSheet("font-weight: bold; font-size: 14px;")
        self.btn_calculate.clicked.connect(self._on_calculate)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        calc_lay.addWidget(self.btn_calculate)
        calc_lay.addWidget(self.progress, 1)
        layout.addLayout(calc_lay)

        self.status_label = QLabel("Ready.")
        layout.addWidget(self.status_label)
        layout.addStretch()

    def update_power_nets(self, net_names: list[str]):
        cur = self.pwr_net_combo.currentText()
        self.pwr_net_combo.clear()
        self.pwr_net_combo.addItems(net_names)
        if cur in net_names:
            self.pwr_net_combo.setCurrentText(cur)

    def _on_calculate(self):
        """Run PDN calculation for selected domain."""
        self.btn_calculate.setEnabled(False)
        self.progress.setValue(0)
        self.status_label.setText("Calculating...")
        try:
            result = self._run_calculation()
            self.progress.setValue(100)
            self.status_label.setText(
                f"Done. |Z11| range: {np.abs(result['z11']).min():.4g} - "
                f"{np.abs(result['z11']).max():.4g} \u03A9")
            self.calculation_done.emit(result)
        except Exception as e:
            self.progress.setValue(0)
            self.status_label.setText(f"Error: {e}")
            QMessageBox.critical(self, "Calculation Error", str(e))
        finally:
            self.btn_calculate.setEnabled(True)

    def _run_calculation(self) -> dict:
        """Dispatch to single-domain or merged calculation."""
        self._validate_inputs()
        domain_idx = self.domain_combo.currentIndex()
        if domain_idx == 0:
            return self._calculate_single_domain('mlo')
        elif domain_idx == 1:
            return self._calculate_single_domain('pcb')
        else:
            return self._calculate_merged()

    def _validate_inputs(self):
        """Pre-flight validation of all inputs before calculation."""
        main = self.window()
        stackup_tab = main.stackup_tab
        geom_tab = main.geometry_tab

        net_name = self.pwr_net_combo.currentText()
        if not net_name:
            raise ValueError("No power net selected. Define power nets in the Stackup tab.")

        if self.freq_start.value() >= self.freq_stop.value():
            raise ValueError("Start frequency must be less than stop frequency.")

        domain_idx = self.domain_combo.currentIndex()
        domains = ['mlo'] if domain_idx == 0 else ['pcb'] if domain_idx == 1 else ['mlo', 'pcb']

        for domain in domains:
            table = stackup_tab.mlo_table if domain == 'mlo' else stackup_tab.pcb_table
            if table.rowCount() == 0:
                raise ValueError(f"No {domain.upper()} stackup layers defined. "
                                 f"Add layers in the Stackup tab.")

            if not stackup_tab.material_db.materials:
                raise ValueError("No materials loaded. Load a material.csv file first.")

            via_params = geom_tab.get_via_params(domain)
            if via_params["hole"] <= 0:
                raise ValueError(f"{domain.upper()} via hole diameter must be > 0.")

        if domain_idx == 2:
            if geom_tab.pwr_lga_count.value() < 1:
                raise ValueError("PWR LGA count must be >= 1 for merged calculation.")
            if geom_tab.gnd_lga_count.value() < 1:
                raise ValueError("GND LGA count must be >= 1 for merged calculation.")

    # ── Helpers ───────────────────────────────────────────

    def _get_freq(self) -> np.ndarray:
        f_start = self.freq_start.value() * 1e6
        f_stop = self.freq_stop.value() * 1e6
        n_pts = self.freq_points.value()
        return np.logspace(np.log10(f_start), np.log10(f_stop), n_pts)

    def _get_domain_params(self, domain: str) -> dict:
        """Extract common parameters for a domain calculation."""
        main = self.window()
        stackup_tab = main.stackup_tab
        geom_tab = main.geometry_tab
        mat_db = stackup_tab.material_db
        pwr_config = stackup_tab.power_net_config

        net_name = self.pwr_net_combo.currentText()
        if not net_name:
            raise ValueError("No power net selected")

        if domain == 'mlo':
            stk = stackup_tab.build_stackup_from_table(stackup_tab.mlo_table)
        else:
            stk = stackup_tab.build_stackup_from_table(stackup_tab.pcb_table)
        if not stk.layers:
            raise ValueError(f"No {domain.upper()} stackup defined")

        pwr_layers = pwr_config.layers_for_net(net_name)
        gnd_layers = pwr_config.gnd_layers()
        if not pwr_layers:
            raise ValueError(f"No layers assigned to {net_name}")
        if not gnd_layers:
            raise ValueError("No GND layers defined")

        pwr_layer = pwr_layers[0]
        dev_side = 'top' if domain == 'mlo' else 'bottom'
        gnd_layer = find_gnd_return_layer(stk, pwr_layer, gnd_layers, device_side=dev_side)
        if gnd_layer is None:
            raise ValueError("No GND return layer found")

        via_params = geom_tab.get_via_params(domain)
        W_eff, L_eff, area = geom_tab.get_substrate_dims(domain)
        r_eff = effective_radius(area)

        hole_r = via_params["hole"] / 2 * 1e-3  # mm → m radius
        metal_name = stk.layers[0].material_name
        conductivity = mat_db.get(metal_name).conductance or 5.8e7

        d_thickness_mm, avg_dk, avg_df = stk.dielectric_between(pwr_layer, gnd_layer, mat_db)
        d_thickness = d_thickness_mm * 1e-3

        if d_thickness <= 0 or avg_dk <= 0:
            raise ValueError(f"Invalid dielectric between L{pwr_layer} and L{gnd_layer}")

        return {
            'stk': stk, 'pwr_layer': pwr_layer, 'gnd_layer': gnd_layer,
            'W_eff': W_eff, 'L_eff': L_eff, 'area': area, 'r_eff': r_eff,
            'hole_r': hole_r, 'conductivity': conductivity,
            'd_thickness': d_thickness, 'avg_dk': avg_dk, 'avg_df': avg_df,
            'net_name': net_name,
        }

    def _build_cavity_and_decaps(self, p: dict, domain: str, freq: np.ndarray,
                                  elements: list, next_node: int) -> int:
        """Add cavity and decap elements. Returns updated next_node."""
        main = self.window()
        geom_tab = main.geometry_tab
        decap_tab = main.decap_tab

        # Cavity: Node 1 → Node 2
        x_port = p['W_eff'] / 2
        y_port = p['L_eff'] / 2
        Z_cavity = cavity_impedance(
            p['W_eff'], p['L_eff'], p['d_thickness'], p['avg_dk'], p['avg_df'],
            p['conductivity'], freq, x_port, y_port, x_port, y_port,
            m_max=15, n_max=15)
        elements.append((1, 2, Z_cavity))

        # Via height for decaps
        if domain == 'mlo':
            via_h = p['stk'].via_height(p['stk'].layers[0].number, p['pwr_layer']) * 1e-3
        else:
            via_h = p['stk'].total_thickness() * 1e-3

        # Decap groups
        decap_groups = decap_tab.get_decap_groups(domain)
        for grp in decap_groups:
            model_path = grp["model_path"]
            n_caps = grp["count"]
            avg_dist_mm = grp["avg_distance_mm"]
            n_via_per_cap = grp["via_count"]
            n_total_vias = n_caps * n_via_per_cap

            path = Path(model_path)
            if path.suffix.lower() == '.s2p':
                Z_cap = s2p_to_impedance(model_path, freq) / n_caps
            else:
                subckt = parse_spice_subckt(model_path)
                Z_cap = spice_to_impedance(subckt.elements, freq) / n_caps

            Z_decap_via = parallel_via_impedance(
                n_total_vias, via_h, p['hole_r'], p['conductivity'], freq)

            r_cluster = avg_dist_mm * 1e-3
            L_spread = spreading_inductance(p['d_thickness'], p['r_eff'], r_cluster)
            Z_spread = 1j * 2 * np.pi * freq * L_spread

            decap_node = next_node
            next_node += 1
            elements.append((1, decap_node, Z_spread + Z_decap_via))
            elements.append((decap_node, 2, Z_cap + Z_decap_via))

        # Bulk caps (PCB only)
        if domain == 'pcb':
            bulk = decap_tab.get_bulk_cap()
            if bulk:
                path = Path(bulk["model_path"])
                n_bulk = bulk["count"]
                if path.suffix.lower() == '.s2p':
                    Z_bulk = s2p_to_impedance(str(path), freq) / n_bulk
                else:
                    subckt = parse_spice_subckt(str(path))
                    Z_bulk = spice_to_impedance(subckt.elements, freq) / n_bulk

                n_bulk_vias = n_bulk * bulk["via_count"]
                Z_bulk_via = parallel_via_impedance(
                    n_bulk_vias, via_h, p['hole_r'], p['conductivity'], freq)

                bulk_node = next_node
                next_node += 1
                elements.append((1, bulk_node, Z_bulk_via))
                elements.append((bulk_node, 2, Z_bulk + Z_bulk_via))

        return next_node

    # ── Single-domain 1-port calculation ──────────────────

    def _calculate_single_domain(self, domain: str) -> dict:
        """1-port Z11 calculation for a single domain."""
        freq = self._get_freq()
        self.progress.setValue(5)

        p = self._get_domain_params(domain)
        self.progress.setValue(15)

        geom_tab = self.window().geometry_tab

        # Node topology:
        # 0: PWR pad (port+), 1: PWR plane, 2: GND plane, 3: GND pad (port-)
        # 4+: decap intermediates
        elements = []
        gnd_pad_node = 3
        next_node = 4

        # Via heights
        if domain == 'mlo':
            via_h = p['stk'].via_height(p['stk'].layers[0].number, p['pwr_layer']) * 1e-3
        else:
            via_h = p['stk'].total_thickness() * 1e-3

        # PWR bump vias: 0 → 1
        n_pwr_vias = geom_tab.pwr_bump_count.value() * geom_tab.via_per_bump.value()
        Z_bump_pwr = parallel_via_impedance(n_pwr_vias, via_h, p['hole_r'], p['conductivity'], freq)
        elements.append((0, 1, Z_bump_pwr))
        self.progress.setValue(25)

        # GND bump vias: 2 → 3
        n_gnd_vias = (geom_tab.gnd_bump_count.value() * geom_tab.via_per_bump.value()
                      + geom_tab.extra_gnd_vias.value())
        gnd_via_h = p['stk'].via_height(p['stk'].layers[0].number, p['gnd_layer']) * 1e-3
        Z_bump_gnd = parallel_via_impedance(n_gnd_vias, gnd_via_h, p['hole_r'], p['conductivity'], freq)
        elements.append((2, gnd_pad_node, Z_bump_gnd))

        # Cavity + decaps
        self._build_cavity_and_decaps(p, domain, freq, elements, next_node)
        self.progress.setValue(80)

        # Solve
        z11 = solve_z11(freq, elements, port_nodes=(0, gnd_pad_node))
        s11 = z_to_s11(z11, z0=1.0)
        self.progress.setValue(95)

        C_plane = plane_capacitance(p['area'], p['d_thickness'], p['avg_dk'])

        return {
            "domain": domain,
            "net_name": p['net_name'],
            "freq": freq,
            "z11": z11,
            "s11": s11,
            "label": f"{domain.upper()} - {p['net_name']}",
            "C_plane": C_plane,
        }

    # ── 2-port calculation for merge ──────────────────────

    def _calculate_domain_2port(self, domain: str, freq: np.ndarray) -> np.ndarray:
        """
        Build 2-port Z-matrix for a domain.
        MLO: port1=device (bumps), port2=LGA side
        PCB: port1=LGA side, port2=plane level (tester side)

        Returns: Z-matrix (n_freq, 2, 2)
        """
        p = self._get_domain_params(domain)
        geom_tab = self.window().geometry_tab

        elements = []

        if domain == 'mlo':
            # Node 0: PWR bump pad (port1+)
            # Node 1: PWR plane
            # Node 2: GND plane
            # Node 3: GND bump pad (port1-)
            # Node 4: LGA PWR pad (port2+)
            # Node 5: LGA GND pad (port2-)
            # Node 6+: decap intermediates
            next_node = 6

            # Bump vias (top → planes)
            via_h_pwr = p['stk'].via_height(p['stk'].layers[0].number, p['pwr_layer']) * 1e-3
            via_h_gnd = p['stk'].via_height(p['stk'].layers[0].number, p['gnd_layer']) * 1e-3
            n_pwr_vias = geom_tab.pwr_bump_count.value() * geom_tab.via_per_bump.value()
            n_gnd_vias = (geom_tab.gnd_bump_count.value() * geom_tab.via_per_bump.value()
                          + geom_tab.extra_gnd_vias.value())

            Z_bump_pwr = parallel_via_impedance(n_pwr_vias, via_h_pwr, p['hole_r'], p['conductivity'], freq)
            Z_bump_gnd = parallel_via_impedance(n_gnd_vias, via_h_gnd, p['hole_r'], p['conductivity'], freq)
            elements.append((0, 1, Z_bump_pwr))
            elements.append((2, 3, Z_bump_gnd))

            # LGA internal vias (planes → LGA pads at bottom of MLO)
            bottom_layer = p['stk'].layers[-1].number
            lga_via_h_pwr = p['stk'].via_height(p['pwr_layer'], bottom_layer) * 1e-3
            lga_via_h_gnd = p['stk'].via_height(p['gnd_layer'], bottom_layer) * 1e-3
            n_lga_pwr = geom_tab.pwr_lga_count.value()
            n_lga_gnd = geom_tab.gnd_lga_count.value()

            Z_lga_pwr = parallel_via_impedance(n_lga_pwr, lga_via_h_pwr, p['hole_r'], p['conductivity'], freq)
            Z_lga_gnd = parallel_via_impedance(n_lga_gnd, lga_via_h_gnd, p['hole_r'], p['conductivity'], freq)
            elements.append((1, 4, Z_lga_pwr))
            elements.append((2, 5, Z_lga_gnd))

            port1_nodes = (0, 3)
            port2_nodes = (4, 5)

        else:  # PCB
            # Node 0: LGA PWR pad on PCB (port1+)
            # Node 1: PWR plane
            # Node 2: GND plane
            # Node 3: LGA GND pad on PCB (port1-)
            # Port 2 = (1, 2) — directly at plane level (tester side)
            # Node 4+: decap intermediates
            next_node = 4

            # LGA-side vias (LGA pads → PCB planes)
            via_h_pwr = p['stk'].via_height(p['stk'].layers[0].number, p['pwr_layer']) * 1e-3
            via_h_gnd = p['stk'].via_height(p['stk'].layers[0].number, p['gnd_layer']) * 1e-3
            n_lga_pwr = geom_tab.pwr_lga_count.value()
            n_lga_gnd = geom_tab.gnd_lga_count.value()

            Z_lga_pwr = parallel_via_impedance(n_lga_pwr, via_h_pwr, p['hole_r'], p['conductivity'], freq)
            Z_lga_gnd = parallel_via_impedance(n_lga_gnd, via_h_gnd, p['hole_r'], p['conductivity'], freq)
            elements.append((0, 1, Z_lga_pwr))
            elements.append((2, 3, Z_lga_gnd))

            port1_nodes = (0, 3)
            port2_nodes = (1, 2)

        # Cavity + decaps (always between nodes 1 and 2)
        self._build_cavity_and_decaps(p, domain, freq, elements, next_node)

        # Solve 2-port with differential ports
        z_2port = solve_z_2port_diff(freq, elements, port1_nodes, port2_nodes)
        return z_2port

    def _calculate_lga_impedance(self, freq: np.ndarray) -> np.ndarray:
        """Calculate LGA ball series impedance."""
        geom_tab = self.window().geometry_tab
        lga = geom_tab.get_lga_params()

        h_ball = lga["ball_height"] * 1e-3  # mm → m
        r_ball = lga["ball_diameter"] / 2 * 1e-3  # mm → m
        n_pwr = lga["pwr_count"]
        n_gnd = lga["gnd_count"]

        # Model LGA balls as short vias using solder conductivity
        Z_pwr = parallel_via_impedance(n_pwr, h_ball, r_ball, SOLDER_CONDUCTIVITY, freq)
        Z_gnd = parallel_via_impedance(n_gnd, h_ball, r_ball, SOLDER_CONDUCTIVITY, freq)

        # Series: current goes through PWR balls and returns through GND balls
        return Z_pwr + Z_gnd

    # ── Merged MLO+PCB calculation ────────────────────────

    def _calculate_merged(self) -> dict:
        """MLO+PCB merged calculation via ABCD cascade."""
        freq = self._get_freq()
        net_name = self.pwr_net_combo.currentText()
        if not net_name:
            raise ValueError("No power net selected")

        self.progress.setValue(5)
        self.status_label.setText("Calculating MLO 2-port...")

        # MLO 2-port
        z_mlo_2port = self._calculate_domain_2port('mlo', freq)
        self.progress.setValue(35)

        self.status_label.setText("Calculating PCB 2-port...")

        # PCB 2-port
        z_pcb_2port = self._calculate_domain_2port('pcb', freq)
        self.progress.setValue(65)

        self.status_label.setText("Computing LGA impedance...")

        # LGA series impedance
        z_lga = self._calculate_lga_impedance(freq)
        self.progress.setValue(75)

        self.status_label.setText("Cascading MLO + LGA + PCB...")

        # Cascade
        z11 = merge_mlo_pcb(z_mlo_2port, z_pcb_2port, z_lga, freq)
        s11 = z_to_s11(z11, z0=1.0)
        self.progress.setValue(95)

        # Plane capacitance metadata from MLO
        p_mlo = self._get_domain_params('mlo')
        C_plane = plane_capacitance(p_mlo['area'], p_mlo['d_thickness'], p_mlo['avg_dk'])

        return {
            "domain": "merged",
            "net_name": net_name,
            "freq": freq,
            "z11": z11,
            "s11": s11,
            "label": f"Merged - {net_name}",
            "C_plane": C_plane,
        }

    def get_state(self) -> dict:
        """Serialize simulation settings."""
        return {
            "domain_index": self.domain_combo.currentIndex(),
            "freq_start_mhz": self.freq_start.value(),
            "freq_stop_mhz": self.freq_stop.value(),
            "freq_points": self.freq_points.value(),
        }

    def set_state(self, state: dict):
        """Restore simulation settings."""
        self.domain_combo.setCurrentIndex(state.get("domain_index", 0))
        self.freq_start.setValue(state.get("freq_start_mhz", 1.0))
        self.freq_stop.setValue(state.get("freq_stop_mhz", 1000.0))
        self.freq_points.setValue(state.get("freq_points", 201))
