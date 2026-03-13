"""Main window: Tab-based with persistent plot panel."""

import json
from pathlib import Path

import numpy as np

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFileDialog, QMainWindow, QMenu, QMenuBar, QMessageBox,
    QSplitter, QStatusBar, QTabWidget, QVBoxLayout, QWidget,
)

from ..settings import load_settings, save_settings
from .stackup_tab import StackupTab
from .geometry_tab import GeometryTab
from .decap_tab import DecapTab
from .simulation_tab import SimulationTab
from .results_tab import ResultsTab


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = load_settings()
        self.setWindowTitle("PDN Impedance Calculator")
        geo = self.settings.get("window_geometry", [100, 100, 1400, 900])
        self.setGeometry(*geo)

        self._build_menu()
        self._build_central()
        self._build_statusbar()
        self._setup_shortcuts()
        self._connect_signals()

        # Auto-load materials if path saved
        mat_folder = self.settings.get("material_folder", "")
        if mat_folder:
            mat_path = Path(mat_folder) / "material.csv"
            if mat_path.exists():
                try:
                    self.stackup_tab.material_db.load_csv(mat_path)
                    n = len(self.stackup_tab.material_db)
                    self.stackup_tab.mat_status.setText(f"{n} materials loaded")
                    self.stackup_tab.mat_path_label.setText(str(mat_path))
                except Exception:
                    pass

    def _build_menu(self):
        menubar = self.menuBar()

        # File menu
        file_menu = menubar.addMenu("File")
        file_menu.addAction("New Project", self._new_project)
        file_menu.addAction("Open Project...", self._open_project)
        file_menu.addAction("Save Project...", self._save_project)
        file_menu.addSeparator()
        file_menu.addAction("Exit", self.close)

        # Settings menu
        settings_menu = menubar.addMenu("Settings")
        settings_menu.addAction("Set Material Folder...", self._set_material_folder)

        # Help menu
        help_menu = menubar.addMenu("Help")
        help_menu.addAction("About", self._about)

    def _build_central(self):
        splitter = QSplitter(Qt.Horizontal)

        # Left: tabs
        self.tabs = QTabWidget()

        self.stackup_tab = StackupTab(self.settings)
        self.geometry_tab = GeometryTab(self.settings)
        self.decap_tab = DecapTab(self.settings)
        self.simulation_tab = SimulationTab(self.settings)
        self.results_tab = ResultsTab()

        self.tabs.addTab(self.stackup_tab, "1. Stackup && Materials")
        self.tabs.addTab(self.geometry_tab, "2. Geometry && Via")
        self.tabs.addTab(self.decap_tab, "3. Decap Config")
        self.tabs.addTab(self.simulation_tab, "4. Simulation")
        self.tabs.addTab(self.results_tab, "5. Results")

        splitter.addWidget(self.tabs)
        splitter.setStretchFactor(0, 1)

        self.setCentralWidget(splitter)

    def _build_statusbar(self):
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("Ready.")

    def _setup_shortcuts(self):
        QShortcut(QKeySequence("Ctrl+S"), self, self._save_project)
        QShortcut(QKeySequence("Ctrl+O"), self, self._open_project)
        QShortcut(QKeySequence("Ctrl+N"), self, self._new_project)
        QShortcut(QKeySequence("Ctrl+R"), self, self._run_calculation_shortcut)

    def _run_calculation_shortcut(self):
        self.simulation_tab._on_calculate()

    def _connect_signals(self):
        self.stackup_tab.data_changed.connect(self._on_data_changed)
        self.geometry_tab.data_changed.connect(self._on_data_changed)
        self.decap_tab.data_changed.connect(self._on_data_changed)
        self.simulation_tab.calculation_done.connect(self._on_calculation_done)

    def _on_data_changed(self):
        """Update simulation tab when input data changes."""
        net_names = self.stackup_tab.power_net_config.power_net_names()
        self.simulation_tab.update_power_nets(net_names)

    def _on_calculation_done(self, result: dict):
        """Forward calculation result to results tab."""
        self.results_tab.add_result(result)
        self.tabs.setCurrentWidget(self.results_tab)
        z_mag = np.abs(result['z11'])
        self.status_bar.showMessage(
            f"Calculation complete: {result['label']} | "
            f"|Z11| range: {z_mag.min():.4g} - {z_mag.max():.4g} \u03A9"
        )

    # ── Menu actions ─────────────────────────────────────
    def _new_project(self):
        """Reset all tabs to default state."""
        self.stackup_tab.mlo_table.setRowCount(0)
        self.stackup_tab.pcb_table.setRowCount(0)
        self.stackup_tab.pwr_table.setRowCount(0)
        self.stackup_tab.power_net_config.entries.clear()
        self.stackup_tab.gnd_info.setText("No pairings detected.")

        self.geometry_tab.mlo_circle.setChecked(True)
        self.geometry_tab.mlo_diameter.setValue(35.0)
        self.geometry_tab.pcb_circle.setChecked(True)
        self.geometry_tab.pcb_diameter.setValue(45.0)

        self.decap_tab.mlo_decap_table.setRowCount(0)
        self.decap_tab.pcb_decap_table.setRowCount(0)
        self.decap_tab.bulk_model_path = ""
        self.decap_tab.bulk_model_label.setText("No model")
        self.decap_tab.bulk_count.setValue(0)

        self.simulation_tab.domain_combo.setCurrentIndex(0)
        self.simulation_tab.pwr_net_combo.clear()
        self.simulation_tab.status_label.setText("Ready.")
        self.simulation_tab.progress.setValue(0)

        self.results_tab.results.clear()
        self.results_tab._rebuild_toggles()
        self.results_tab._update_plots()
        self.results_tab._update_summary()

        self.setWindowTitle("PDN Impedance Calculator")

    def _open_project(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open Project", "", "PDN Project (*.pdn_proj);;All Files (*)")
        if not path:
            return
        try:
            with open(path, 'r') as f:
                proj = json.load(f)

            if "stackup" in proj:
                self.stackup_tab.set_state(proj["stackup"])
            if "geometry" in proj:
                self.geometry_tab.set_state(proj["geometry"])
            if "decap" in proj:
                self.decap_tab.set_state(proj["decap"])
            if "simulation" in proj:
                self.simulation_tab.set_state(proj["simulation"])

            net_names = self.stackup_tab.power_net_config.power_net_names()
            self.simulation_tab.update_power_nets(net_names)

            self.settings["last_project_path"] = path
            self.setWindowTitle(f"PDN Impedance Calculator - {Path(path).stem}")
            QMessageBox.information(self, "Info", f"Project loaded: {path}")
        except Exception as e:
            QMessageBox.critical(self, "Error", str(e))

    def _save_project(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Project", "project.pdn_proj",
            "PDN Project (*.pdn_proj)")
        if not path:
            return
        try:
            proj = {
                "stackup": self.stackup_tab.get_state(),
                "geometry": self.geometry_tab.get_state(),
                "decap": self.decap_tab.get_state(),
                "simulation": self.simulation_tab.get_state(),
            }
            with open(path, 'w') as f:
                json.dump(proj, f, indent=2)
            self.settings["last_project_path"] = path
            self.setWindowTitle(f"PDN Impedance Calculator - {Path(path).stem}")
            QMessageBox.information(self, "Info", f"Project saved: {path}")
        except Exception as e:
            QMessageBox.critical(self, "Error", str(e))

    def _set_material_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Material Folder")
        if folder:
            self.settings["material_folder"] = folder
            mat_path = Path(folder) / "material.csv"
            if mat_path.exists():
                self.stackup_tab.material_db.load_csv(mat_path)
                n = len(self.stackup_tab.material_db)
                self.stackup_tab.mat_status.setText(f"{n} materials loaded")
                self.stackup_tab.mat_path_label.setText(str(mat_path))
                self.stackup_tab._refresh_material_combos(self.stackup_tab.mlo_table)
                self.stackup_tab._refresh_material_combos(self.stackup_tab.pcb_table)

    def _about(self):
        QMessageBox.about(self, "About",
            "PDN Impedance Calculator\n\n"
            "SOC Probe Card PDN impedance estimation tool.\n"
            "Phase 4: Validation & Polish\n\n"
            "Shortcuts: Ctrl+N New, Ctrl+O Open, Ctrl+S Save, Ctrl+R Run")

    def closeEvent(self, event):
        geo = self.geometry()
        self.settings["window_geometry"] = [geo.x(), geo.y(), geo.width(), geo.height()]
        save_settings(self.settings)
        super().closeEvent(event)
