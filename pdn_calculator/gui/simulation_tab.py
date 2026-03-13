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
from ..pdn_network import solve_z11, z_to_s11
from ..substrate import effective_radius
from ..stackup import find_gnd_return_layer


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
        self.domain_combo.addItems(["MLO Only", "PCB Only"])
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
        """Execute the PDN impedance calculation."""
        # Get references to other tabs via parent (main window)
        main = self.window()
        stackup_tab = main.stackup_tab
        geom_tab = main.geometry_tab
        decap_tab = main.decap_tab

        domain = 'mlo' if self.domain_combo.currentIndex() == 0 else 'pcb'
        net_name = self.pwr_net_combo.currentText()
        if not net_name:
            raise ValueError("No power net selected")

        # Frequency grid (log spacing)
        f_start = self.freq_start.value() * 1e6  # MHz → Hz
        f_stop = self.freq_stop.value() * 1e6
        n_pts = self.freq_points.value()
        freq = np.logspace(np.log10(f_start), np.log10(f_stop), n_pts)
        self.progress.setValue(5)

        # Stackup
        if domain == 'mlo':
            stk = stackup_tab.build_stackup_from_table(stackup_tab.mlo_table)
        else:
            stk = stackup_tab.build_stackup_from_table(stackup_tab.pcb_table)
        if not stk.layers:
            raise ValueError(f"No {domain.upper()} stackup defined")

        mat_db = stackup_tab.material_db
        pwr_config = stackup_tab.power_net_config

        # Power net layers
        pwr_layers = pwr_config.layers_for_net(net_name)
        gnd_layers = pwr_config.gnd_layers()
        if not pwr_layers:
            raise ValueError(f"No layers assigned to {net_name}")
        if not gnd_layers:
            raise ValueError("No GND layers defined")

        pwr_layer = pwr_layers[0]  # Use first PWR layer
        dev_side = 'top' if domain == 'mlo' else 'bottom'
        gnd_layer = find_gnd_return_layer(stk, pwr_layer, gnd_layers, device_side=dev_side)
        if gnd_layer is None:
            raise ValueError("No GND return layer found")

        self.progress.setValue(10)

        # Geometry
        via_params = geom_tab.get_via_params(domain)
        W_eff, L_eff, area = geom_tab.get_substrate_dims(domain)
        r_eff = effective_radius(area)

        # Via parameters → SI
        hole_r = via_params["hole"] / 2 * 1e-3  # mm → m radius
        metal_name = stk.layers[0].material_name  # use first metal for conductivity
        conductivity = mat_db.get(metal_name).conductance or 5.8e7

        # Dielectric between PWR and GND
        d_thickness_mm, avg_dk, avg_df = stk.dielectric_between(pwr_layer, gnd_layer, mat_db)
        d_thickness = d_thickness_mm * 1e-3  # mm → m

        if d_thickness <= 0 or avg_dk <= 0:
            raise ValueError(f"Invalid dielectric between L{pwr_layer} and L{gnd_layer}")

        self.progress.setValue(20)

        # ── Build circuit elements ──
        # Node 0: PWR pad (device port +)
        # Node 1: PWR plane
        # Node 2: GND plane
        # Node 3: GND pad (device port -)
        # Node 4+: Decap intermediate nodes
        #
        # Physical current path:
        #   PWR pad → PWR bump vias → PWR plane → (cavity || decaps) → GND plane → GND bump vias → GND pad
        # Port: (0, 3) — measures full PDN impedance including both via paths

        elements = []
        gnd_pad_node = 3
        next_node = 4

        # Via height: for MLO, buried via from top to PWR plane; for PCB, through via
        if domain == 'mlo':
            via_h = stk.via_height(stk.layers[0].number, pwr_layer) * 1e-3  # mm → m
        else:
            via_h = stk.total_thickness() * 1e-3  # through via

        # 1) Bump PWR via: Node 0 → Node 1
        n_pwr_bumps = geom_tab.pwr_bump_count.value()
        via_per_bump = geom_tab.via_per_bump.value()
        n_pwr_vias = n_pwr_bumps * via_per_bump
        Z_bump_pwr = parallel_via_impedance(n_pwr_vias, via_h, hole_r, conductivity, freq)
        elements.append((0, 1, Z_bump_pwr))
        self.progress.setValue(30)

        # 2) Bump GND via: Node 2 (GND plane) → Node 3 (GND pad)
        n_gnd_bumps = geom_tab.gnd_bump_count.value()
        n_gnd_vias = n_gnd_bumps * via_per_bump + geom_tab.extra_gnd_vias.value()
        gnd_via_h = stk.via_height(stk.layers[0].number, gnd_layer) * 1e-3
        Z_bump_gnd = parallel_via_impedance(n_gnd_vias, gnd_via_h, hole_r, conductivity, freq)
        elements.append((2, gnd_pad_node, Z_bump_gnd))

        # 3) Plane cavity: Node 1 → Node 2
        # Place port at center for self-impedance (Z11 of cavity)
        x_port = W_eff / 2
        y_port = L_eff / 2
        Z_cavity = cavity_impedance(
            W_eff, L_eff, d_thickness, avg_dk, avg_df, conductivity,
            freq, x_port, y_port, x_port, y_port, m_max=15, n_max=15)
        elements.append((1, 2, Z_cavity))
        self.progress.setValue(50)

        # 4) Decap branches
        decap_groups = decap_tab.get_decap_groups(domain)
        for i, grp in enumerate(decap_groups):
            model_path = grp["model_path"]
            n_caps = grp["count"]
            avg_dist_mm = grp["avg_distance_mm"]
            n_via_per_cap = grp["via_count"]
            n_total_vias = n_caps * n_via_per_cap

            # Cap impedance
            p = Path(model_path)
            if p.suffix.lower() == '.s2p':
                Z_cap = s2p_to_impedance(model_path, freq) / n_caps
            else:
                subckt = parse_spice_subckt(model_path)
                Z_cap = spice_to_impedance(subckt.elements, freq) / n_caps

            # Via impedance for decap
            Z_decap_via = parallel_via_impedance(
                n_total_vias, via_h, hole_r, conductivity, freq)

            # Spreading inductance
            r_cluster = avg_dist_mm * 1e-3  # mm → m (approximate cluster radius)
            L_spread = spreading_inductance(d_thickness, r_eff, r_cluster)
            Z_spread = 1j * 2 * np.pi * freq * L_spread

            # Decap branch: Node 1 → [spread + via + cap + via] → Node 2
            decap_node = next_node
            next_node += 1
            Z_series_top = Z_spread + Z_decap_via
            elements.append((1, decap_node, Z_series_top))
            Z_series_bot = Z_cap + Z_decap_via
            elements.append((decap_node, 2, Z_series_bot))

        self.progress.setValue(70)

        # 5) PCB Bulk cap (if PCB domain)
        if domain == 'pcb':
            bulk = decap_tab.get_bulk_cap()
            if bulk:
                p = Path(bulk["model_path"])
                n_bulk = bulk["count"]
                if p.suffix.lower() == '.s2p':
                    Z_bulk = s2p_to_impedance(str(p), freq) / n_bulk
                else:
                    subckt = parse_spice_subckt(str(p))
                    Z_bulk = spice_to_impedance(subckt.elements, freq) / n_bulk

                n_bulk_vias = n_bulk * bulk["via_count"]
                Z_bulk_via = parallel_via_impedance(
                    n_bulk_vias, via_h, hole_r, conductivity, freq)

                bulk_node = next_node
                next_node += 1
                elements.append((1, bulk_node, Z_bulk_via))
                elements.append((bulk_node, 2, Z_bulk + Z_bulk_via))

        self.progress.setValue(80)

        # ── Solve ──
        z11 = solve_z11(freq, elements, port_nodes=(0, gnd_pad_node))
        s11 = z_to_s11(z11, z0=1.0)
        self.progress.setValue(95)

        # Plane capacitance (for result metadata)
        C_plane = plane_capacitance(area, d_thickness, avg_dk)

        return {
            "domain": domain,
            "net_name": net_name,
            "freq": freq,
            "z11": z11,
            "s11": s11,
            "label": f"{domain.upper()} - {net_name}",
            "C_plane": C_plane,
        }
