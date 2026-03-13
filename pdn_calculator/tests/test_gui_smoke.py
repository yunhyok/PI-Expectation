"""Smoke tests for GUI — headless import and simulation pipeline."""

import os
import sys
import tempfile
from pathlib import Path

import numpy as np
import pytest

os.environ['QT_QPA_PLATFORM'] = 'offscreen'

from PySide6.QtWidgets import QApplication

# Need a QApplication for widget tests
app = QApplication.instance() or QApplication(sys.argv)


@pytest.fixture
def material_csv():
    f = tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False)
    f.write("name,conductance,dk,df\nCopper,5.8e7,,\nFR4,,4.2,0.02\n")
    f.close()
    yield f.name
    Path(f.name).unlink()


@pytest.fixture
def stackup_csv():
    content = (
        "number,name,thickness,material\n"
        "1,Top Metal,0.018,Copper\n"
        "2,Prepreg1,0.060,FR4\n"
        "3,GND Plane,0.018,Copper\n"
        "4,Core1,0.200,FR4\n"
        "5,PWR Plane,0.018,Copper\n"
        "6,Prepreg2,0.060,FR4\n"
        "7,Bottom Metal,0.018,Copper\n"
    )
    f = tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False)
    f.write(content)
    f.close()
    yield f.name
    Path(f.name).unlink()


@pytest.fixture
def power_csv():
    f = tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False)
    f.write("priority,pwr_name,layer_number\n0,GND,3\n1,VDD,5\n")
    f.close()
    yield f.name
    Path(f.name).unlink()


@pytest.fixture
def cap_spice():
    content = (
        ".SUBCKT CAP100NF 1 2\n"
        "R1 1 3 0.01\n"
        "L1 3 4 0.5N\n"
        "C1 4 2 100N\n"
        ".ENDS CAP100NF\n"
    )
    f = tempfile.NamedTemporaryFile(mode='w', suffix='.cir', delete=False)
    f.write(content)
    f.close()
    yield f.name
    Path(f.name).unlink()


class TestMainWindowCreation:
    def test_create(self):
        from pdn_calculator.gui.main_window import MainWindow
        w = MainWindow()
        assert w.tabs.count() == 5

    def test_tabs_accessible(self):
        from pdn_calculator.gui.main_window import MainWindow
        w = MainWindow()
        assert w.stackup_tab is not None
        assert w.geometry_tab is not None
        assert w.decap_tab is not None
        assert w.simulation_tab is not None
        assert w.results_tab is not None


class TestStackupTab:
    def test_load_material(self, material_csv):
        from pdn_calculator.gui.main_window import MainWindow
        w = MainWindow()
        w.stackup_tab.material_db.load_csv(material_csv)
        assert len(w.stackup_tab.material_db) == 2

    def test_import_stackup(self, material_csv, stackup_csv):
        from pdn_calculator.gui.main_window import MainWindow
        w = MainWindow()
        w.stackup_tab.material_db.load_csv(material_csv)
        from pdn_calculator.stackup import Stackup
        stk = Stackup()
        stk.load_csv(stackup_csv, w.stackup_tab.material_db)
        assert len(stk.layers) == 7


class TestGeometryTab:
    def test_substrate_dims(self):
        from pdn_calculator.gui.main_window import MainWindow
        w = MainWindow()
        W, L, area = w.geometry_tab.get_substrate_dims('mlo')
        assert area > 0
        assert W > 0


class TestSimulationPipeline:
    def test_calculation_flow(self, material_csv, stackup_csv, power_csv, cap_spice):
        """Test full single-domain calculation pipeline."""
        from pdn_calculator.gui.main_window import MainWindow
        w = MainWindow()

        # Setup materials
        w.stackup_tab.material_db.load_csv(material_csv)

        # Import MLO stackup
        from pdn_calculator.stackup import Stackup
        stk = Stackup()
        stk.load_csv(stackup_csv, w.stackup_tab.material_db)
        w.stackup_tab.mlo_stackup = stk

        # Populate the MLO table manually
        from PySide6.QtWidgets import QComboBox, QTableWidgetItem
        from PySide6.QtCore import Qt
        table = w.stackup_tab.mlo_table
        table.blockSignals(True)
        table.setRowCount(0)
        for layer in stk.layers:
            r = table.rowCount()
            table.insertRow(r)
            table.setItem(r, 0, QTableWidgetItem(str(layer.number)))
            table.setItem(r, 1, QTableWidgetItem(layer.name))
            table.setItem(r, 2, QTableWidgetItem(str(layer.thickness)))
            combo = QComboBox()
            combo.addItems(sorted(w.stackup_tab.material_db.materials.keys()))
            combo.setCurrentText(layer.material_name)
            table.setCellWidget(r, 3, combo)
            item = QTableWidgetItem("")
            item.setFlags(item.flags() & ~Qt.ItemIsEditable)
            table.setItem(r, 4, item)
        table.blockSignals(False)

        # Power nets — populate table first, then sync config from table
        from pdn_calculator.power_net import PowerNetConfig
        tmp_config = PowerNetConfig()
        tmp_config.load_csv(power_csv)

        pwr_table = w.stackup_tab.pwr_table
        pwr_table.blockSignals(True)
        pwr_table.setRowCount(0)
        for entry in tmp_config.entries:
            r = pwr_table.rowCount()
            pwr_table.insertRow(r)
            pwr_table.setItem(r, 0, QTableWidgetItem(str(entry.priority)))
            pwr_table.setItem(r, 1, QTableWidgetItem(entry.pwr_name))
            pwr_table.setItem(r, 2, QTableWidgetItem(str(entry.layer_number)))
        pwr_table.blockSignals(False)
        w.stackup_tab._on_stackup_changed()

        # Verify power net shows up
        w.simulation_tab.update_power_nets(
            w.stackup_tab.power_net_config.power_net_names())
        assert w.simulation_tab.pwr_net_combo.count() > 0

        # Add a decap group
        decap_table = w.decap_tab.mlo_decap_table
        decap_table.insertRow(0)
        decap_table.setItem(0, 0, QTableWidgetItem("1"))
        decap_table.setItem(0, 1, QTableWidgetItem(cap_spice))
        decap_table.setItem(0, 2, QTableWidgetItem("10"))
        decap_table.setItem(0, 3, QTableWidgetItem("5.0"))
        decap_table.setItem(0, 4, QTableWidgetItem("2.0"))
        combo = QComboBox()
        combo.addItems(["Top", "Bottom"])
        combo.setCurrentText("Top")
        decap_table.setCellWidget(0, 5, combo)

        # Set domain to MLO
        w.simulation_tab.domain_combo.setCurrentIndex(0)

        # Run calculation
        result = w.simulation_tab._run_calculation()

        # Validate result
        assert "z11" in result
        assert "s11" in result
        assert "freq" in result
        assert len(result["freq"]) > 0
        assert np.all(np.isfinite(result["z11"]))
        z_mag = np.abs(result["z11"])
        print(f"|Z11| range: {z_mag.min():.4g} — {z_mag.max():.4g} ohm")
        assert z_mag.min() > 0
        assert z_mag.max() < 1e6

        # Test results tab
        w.results_tab.add_result(result)
        assert len(w.results_tab.results) == 1
        assert w.results_tab.summary_table.rowCount() == 1
