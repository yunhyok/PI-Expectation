"""Tab 1: Stackup & Materials."""

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox, QFileDialog, QGroupBox, QHBoxLayout, QHeaderView, QLabel,
    QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
    QWidget,
)

from ..material_db import MaterialDB
from ..stackup import Stackup, find_gnd_return_layer
from ..power_net import PowerNetConfig
from .widgets.stackup_view import StackupCrossSectionView

COLOR_METAL = QColor(173, 216, 230)       # light blue
COLOR_DIELECTRIC = QColor(255, 228, 181)  # amber
COLOR_GND = QColor(144, 238, 144)         # light green


class StackupTab(QWidget):
    data_changed = Signal()

    def __init__(self, settings: dict, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.material_db = MaterialDB()
        self.mlo_stackup = Stackup()
        self.pcb_stackup = Stackup()
        self.power_net_config = PowerNetConfig()
        self._build_ui()

    # ── UI ───────────────────────────────────────────────
    def _build_ui(self):
        layout = QVBoxLayout(self)

        # Material DB section
        mat_group = QGroupBox("Material Database")
        mat_lay = QHBoxLayout(mat_group)
        self.mat_status = QLabel("No materials loaded")
        self.mat_path_label = QLabel("")
        btn_load_mat = QPushButton("Load material.csv...")
        btn_load_mat.clicked.connect(self._load_material)
        mat_lay.addWidget(self.mat_status)
        mat_lay.addWidget(self.mat_path_label, 1)
        mat_lay.addWidget(btn_load_mat)
        layout.addWidget(mat_group)

        # MLO Stackup
        mlo_group = QGroupBox("MLO Stackup (Top=Device, Bottom=PCB)")
        mlo_lay = QVBoxLayout(mlo_group)
        self.mlo_table = self._make_stackup_table()
        mlo_btn_lay = QHBoxLayout()
        for text, slot in [("Add Layer", lambda: self._add_row(self.mlo_table)),
                           ("Remove", lambda: self._remove_row(self.mlo_table)),
                           ("Move Up", lambda: self._move_row(self.mlo_table, -1)),
                           ("Move Down", lambda: self._move_row(self.mlo_table, 1)),
                           ("Import CSV...", lambda: self._import_stackup_csv('mlo'))]:
            b = QPushButton(text)
            b.clicked.connect(slot)
            mlo_btn_lay.addWidget(b)
        mlo_btn_lay.addStretch()
        mlo_lay.addLayout(mlo_btn_lay)
        mlo_lay.addWidget(self.mlo_table)
        self.mlo_xsection = StackupCrossSectionView()
        mlo_lay.addWidget(self.mlo_xsection)
        layout.addWidget(mlo_group)

        # PCB Stackup
        pcb_group = QGroupBox("PCB Stackup (Top=Tester, Bottom=MLO/Device)")
        pcb_lay = QVBoxLayout(pcb_group)
        self.pcb_table = self._make_stackup_table()
        pcb_btn_lay = QHBoxLayout()
        for text, slot in [("Add Layer", lambda: self._add_row(self.pcb_table)),
                           ("Remove", lambda: self._remove_row(self.pcb_table)),
                           ("Move Up", lambda: self._move_row(self.pcb_table, -1)),
                           ("Move Down", lambda: self._move_row(self.pcb_table, 1)),
                           ("Import CSV...", lambda: self._import_stackup_csv('pcb'))]:
            b = QPushButton(text)
            b.clicked.connect(slot)
            pcb_btn_lay.addWidget(b)
        pcb_btn_lay.addStretch()
        pcb_lay.addLayout(pcb_btn_lay)
        pcb_lay.addWidget(self.pcb_table)
        self.pcb_xsection = StackupCrossSectionView()
        pcb_lay.addWidget(self.pcb_xsection)
        layout.addWidget(pcb_group)

        # Power Net Assignment
        pwr_group = QGroupBox("Power Net Assignment")
        pwr_lay = QVBoxLayout(pwr_group)
        self.pwr_table = QTableWidget(0, 3)
        self.pwr_table.setHorizontalHeaderLabels(["Priority", "PWR Name", "Layer #"])
        self.pwr_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        pwr_btn_lay = QHBoxLayout()
        for text, slot in [("Add", self._add_power_net_row),
                           ("Remove", self._remove_power_net_row),
                           ("Import CSV...", self._import_power_net_csv)]:
            b = QPushButton(text)
            b.clicked.connect(slot)
            pwr_btn_lay.addWidget(b)
        pwr_btn_lay.addStretch()
        pwr_lay.addLayout(pwr_btn_lay)
        pwr_lay.addWidget(self.pwr_table)
        layout.addWidget(pwr_group)

        # GND Return Pairing
        gnd_group = QGroupBox("GND Return Pairing (auto-detected)")
        gnd_lay = QVBoxLayout(gnd_group)
        self.gnd_info = QLabel("Load stackup and power nets to see pairings.")
        self.gnd_info.setWordWrap(True)
        gnd_lay.addWidget(self.gnd_info)
        layout.addWidget(gnd_group)

        self.mlo_table.cellChanged.connect(self._on_stackup_changed)
        self.pcb_table.cellChanged.connect(self._on_stackup_changed)
        self.pwr_table.cellChanged.connect(self._on_stackup_changed)

    # ── Stackup table helpers ────────────────────────────
    def _make_stackup_table(self) -> QTableWidget:
        t = QTableWidget(0, 5)
        t.setHorizontalHeaderLabels(["Layer #", "Name", "Thickness (mm)", "Material", "Type"])
        t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        return t

    def _add_row(self, table: QTableWidget):
        r = table.rowCount()
        table.insertRow(r)
        table.setItem(r, 0, QTableWidgetItem(str(r + 1)))
        table.setItem(r, 1, QTableWidgetItem("New Layer"))
        table.setItem(r, 2, QTableWidgetItem("0.060"))
        combo = QComboBox()
        combo.addItems(sorted(self.material_db.materials.keys()))
        combo.currentTextChanged.connect(lambda: self._update_type_column(table))
        table.setCellWidget(r, 3, combo)
        item = QTableWidgetItem("")
        item.setFlags(item.flags() & ~Qt.ItemIsEditable)
        table.setItem(r, 4, item)
        self._update_type_column(table)

    def _remove_row(self, table: QTableWidget):
        row = table.currentRow()
        if row >= 0:
            table.removeRow(row)
            self._renumber_layers(table)
            self._on_stackup_changed()

    def _move_row(self, table: QTableWidget, direction: int):
        row = table.currentRow()
        target = row + direction
        if row < 0 or target < 0 or target >= table.rowCount():
            return
        # Swap row data
        for col in range(table.columnCount()):
            if col == 3:  # combo
                w1 = table.cellWidget(row, col)
                w2 = table.cellWidget(target, col)
                if w1 and w2:
                    t1, t2 = w1.currentText(), w2.currentText()
                    w1.setCurrentText(t2)
                    w2.setCurrentText(t1)
            else:
                i1 = table.item(row, col)
                i2 = table.item(target, col)
                if i1 and i2:
                    t1, t2 = i1.text(), i2.text()
                    i1.setText(t2)
                    i2.setText(t1)
        table.setCurrentCell(target, table.currentColumn())
        self._renumber_layers(table)
        self._on_stackup_changed()

    def _renumber_layers(self, table: QTableWidget):
        table.blockSignals(True)
        for r in range(table.rowCount()):
            item = table.item(r, 0)
            if item:
                item.setText(str(r + 1))
        table.blockSignals(False)

    def _update_type_column(self, table: QTableWidget):
        table.blockSignals(True)
        for r in range(table.rowCount()):
            combo = table.cellWidget(r, 3)
            item = table.item(r, 4)
            if combo and item:
                mat_name = combo.currentText()
                if mat_name in self.material_db.materials:
                    mat = self.material_db.get(mat_name)
                    if mat.is_metal:
                        item.setText("Metal")
                        self._color_row(table, r, COLOR_METAL)
                    elif mat.is_dielectric:
                        item.setText("Dielectric")
                        self._color_row(table, r, COLOR_DIELECTRIC)
                    else:
                        item.setText("?")
        table.blockSignals(False)

    def _color_row(self, table: QTableWidget, row: int, color: QColor):
        for c in range(table.columnCount()):
            item = table.item(row, c)
            if item:
                item.setBackground(color)

    # ── Load / Import ────────────────────────────────────
    def _load_material(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Load Material CSV", "", "CSV Files (*.csv)")
        if not path:
            return
        try:
            self.material_db = MaterialDB()
            self.material_db.load_csv(path)
            self.mat_status.setText(
                f"{len(self.material_db)} materials loaded "
                f"({len(self.material_db.metals())} metals, "
                f"{len(self.material_db.dielectrics())} dielectrics)")
            self.mat_path_label.setText(path)
            self.settings["material_folder"] = str(Path(path).parent)
            self._refresh_material_combos(self.mlo_table)
            self._refresh_material_combos(self.pcb_table)
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to load materials:\n{e}")

    def _refresh_material_combos(self, table: QTableWidget):
        names = sorted(self.material_db.materials.keys())
        for r in range(table.rowCount()):
            combo = table.cellWidget(r, 3)
            if combo:
                cur = combo.currentText()
                combo.blockSignals(True)
                combo.clear()
                combo.addItems(names)
                if cur in names:
                    combo.setCurrentText(cur)
                combo.blockSignals(False)
        self._update_type_column(table)

    def _import_stackup_csv(self, domain: str):
        path, _ = QFileDialog.getOpenFileName(
            self, f"Import {domain.upper()} Stackup CSV", "", "CSV Files (*.csv)")
        if not path:
            return
        if not self.material_db.materials:
            QMessageBox.warning(self, "Warning", "Load materials first.")
            return
        try:
            stk = Stackup()
            stk.load_csv(path, self.material_db)
            table = self.mlo_table if domain == 'mlo' else self.pcb_table
            table.blockSignals(True)
            table.setRowCount(0)
            for layer in stk.layers:
                r = table.rowCount()
                table.insertRow(r)
                table.setItem(r, 0, QTableWidgetItem(str(layer.number)))
                table.setItem(r, 1, QTableWidgetItem(layer.name))
                table.setItem(r, 2, QTableWidgetItem(f"{layer.thickness:.4g}"))
                combo = QComboBox()
                combo.addItems(sorted(self.material_db.materials.keys()))
                combo.setCurrentText(layer.material_name)
                combo.currentTextChanged.connect(lambda: self._update_type_column(table))
                table.setCellWidget(r, 3, combo)
                item = QTableWidgetItem("")
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                table.setItem(r, 4, item)
            table.blockSignals(False)
            self._update_type_column(table)
            if domain == 'mlo':
                self.mlo_stackup = stk
            else:
                self.pcb_stackup = stk
            self._on_stackup_changed()
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to import stackup:\n{e}")

    def _import_power_net_csv(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Import Power Net CSV", "", "CSV Files (*.csv)")
        if not path:
            return
        try:
            self.power_net_config = PowerNetConfig()
            self.power_net_config.load_csv(path)
            self.pwr_table.blockSignals(True)
            self.pwr_table.setRowCount(0)
            for entry in self.power_net_config.entries:
                r = self.pwr_table.rowCount()
                self.pwr_table.insertRow(r)
                self.pwr_table.setItem(r, 0, QTableWidgetItem(str(entry.priority)))
                self.pwr_table.setItem(r, 1, QTableWidgetItem(entry.pwr_name))
                self.pwr_table.setItem(r, 2, QTableWidgetItem(str(entry.layer_number)))
            self.pwr_table.blockSignals(False)
            self._on_stackup_changed()
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to import power nets:\n{e}")

    def _add_power_net_row(self):
        r = self.pwr_table.rowCount()
        self.pwr_table.insertRow(r)
        self.pwr_table.setItem(r, 0, QTableWidgetItem("1"))
        self.pwr_table.setItem(r, 1, QTableWidgetItem("VDD"))
        self.pwr_table.setItem(r, 2, QTableWidgetItem("1"))

    def _remove_power_net_row(self):
        row = self.pwr_table.currentRow()
        if row >= 0:
            self.pwr_table.removeRow(row)
            self._on_stackup_changed()

    # ── Data extraction ──────────────────────────────────
    def _on_stackup_changed(self):
        self._sync_power_net_config()
        self._update_gnd_pairing()
        self._update_cross_sections()
        self.data_changed.emit()

    def _update_cross_sections(self):
        """Refresh cross-section views from table data."""
        pwr_layers = set()
        gnd_layer_nums = set()
        for entry in self.power_net_config.entries:
            name_upper = entry.pwr_name.upper()
            if name_upper in ('GND', 'DGND', 'AGND', 'VSS', 'DVSS', 'AVSS'):
                gnd_layer_nums.add(entry.layer_number)
            else:
                pwr_layers.add(entry.layer_number)

        for table, view in [(self.mlo_table, self.mlo_xsection),
                            (self.pcb_table, self.pcb_xsection)]:
            layers = []
            for r in range(table.rowCount()):
                try:
                    num = int(table.item(r, 0).text())
                    name = table.item(r, 1).text()
                    thickness = float(table.item(r, 2).text())
                    type_item = table.item(r, 4)
                    is_metal = type_item and type_item.text() == "Metal"
                    layers.append({
                        "name": name,
                        "thickness_mm": thickness,
                        "is_metal": is_metal,
                        "is_gnd": num in gnd_layer_nums and is_metal,
                        "is_pwr": num in pwr_layers and is_metal,
                    })
                except (ValueError, AttributeError):
                    continue
            view.set_layers(layers)

    def _sync_power_net_config(self):
        from ..power_net import PowerNetEntry
        self.power_net_config.entries.clear()
        for r in range(self.pwr_table.rowCount()):
            try:
                pri = int(self.pwr_table.item(r, 0).text())
                name = self.pwr_table.item(r, 1).text().strip()
                layer = int(self.pwr_table.item(r, 2).text())
                self.power_net_config.entries.append(
                    PowerNetEntry(priority=pri, pwr_name=name, layer_number=layer))
            except (ValueError, AttributeError):
                pass

    def _update_gnd_pairing(self):
        lines = []
        for domain, stk in [("MLO", self.mlo_stackup), ("PCB", self.pcb_stackup)]:
            if not stk.layers:
                continue
            gnd_layers = self.power_net_config.gnd_layers()
            for net_name in self.power_net_config.power_net_names():
                pwr_layers = self.power_net_config.layers_for_net(net_name)
                for pl in pwr_layers:
                    try:
                        stk.get_layer(pl)
                    except ValueError:
                        continue
                    dev_side = 'top' if domain == 'MLO' else 'bottom'
                    gnd = find_gnd_return_layer(stk, pl, gnd_layers, device_side=dev_side)
                    if gnd is not None:
                        try:
                            d, dk, df = stk.dielectric_between(pl, gnd, self.material_db)
                            lines.append(
                                f"{domain}: {net_name} L{pl} \u2192 GND L{gnd} "
                                f"(d={d:.3f}mm, Dk={dk:.2f}, Df={df:.4f})")
                        except Exception:
                            lines.append(f"{domain}: {net_name} L{pl} \u2192 GND L{gnd}")
        self.gnd_info.setText("\n".join(lines) if lines else "No pairings detected.")

    def build_stackup_from_table(self, table: QTableWidget) -> Stackup:
        """Build a Stackup object from the GUI table data."""
        from ..stackup import Layer
        stk = Stackup()
        for r in range(table.rowCount()):
            try:
                num = int(table.item(r, 0).text())
                name = table.item(r, 1).text()
                thickness = float(table.item(r, 2).text())
                combo = table.cellWidget(r, 3)
                mat_name = combo.currentText() if combo else ""
                mat = self.material_db.get(mat_name)
                stk.layers.append(Layer(
                    number=num, name=name, thickness=thickness,
                    material_name=mat_name,
                    is_metal=mat.is_metal, is_dielectric=mat.is_dielectric,
                ))
            except (ValueError, KeyError, AttributeError):
                continue
        return stk

    def get_state(self) -> dict:
        """Serialize tab state for project save."""
        def _table_data(table):
            rows = []
            for r in range(table.rowCount()):
                row = []
                for c in range(table.columnCount()):
                    if c == 3:
                        w = table.cellWidget(r, c)
                        row.append(w.currentText() if w else "")
                    else:
                        item = table.item(r, c)
                        row.append(item.text() if item else "")
                rows.append(row)
            return rows
        return {
            "material_path": self.mat_path_label.text(),
            "mlo_stackup": _table_data(self.mlo_table),
            "pcb_stackup": _table_data(self.pcb_table),
            "power_nets": _table_data(self.pwr_table),
        }

    def set_state(self, state: dict):
        """Restore tab state from project data."""
        # Restore material DB
        mat_path = state.get("material_path", "")
        if mat_path and Path(mat_path).exists():
            self.material_db = MaterialDB()
            self.material_db.load_csv(mat_path)
            n = len(self.material_db)
            self.mat_status.setText(
                f"{n} materials loaded "
                f"({len(self.material_db.metals())} metals, "
                f"{len(self.material_db.dielectrics())} dielectrics)")
            self.mat_path_label.setText(mat_path)

        # Restore stackup tables
        self._restore_stackup_table(self.mlo_table, state.get("mlo_stackup", []))
        self._restore_stackup_table(self.pcb_table, state.get("pcb_stackup", []))

        # Restore power net table
        self._restore_pwr_table(state.get("power_nets", []))

        self._on_stackup_changed()

    def _restore_stackup_table(self, table: QTableWidget, rows: list):
        table.blockSignals(True)
        table.setRowCount(0)
        mat_names = sorted(self.material_db.materials.keys())
        for row_data in rows:
            r = table.rowCount()
            table.insertRow(r)
            for c, val in enumerate(row_data):
                if c == 3:  # material combo
                    combo = QComboBox()
                    combo.addItems(mat_names)
                    combo.setCurrentText(val)
                    combo.currentTextChanged.connect(lambda: self._update_type_column(table))
                    table.setCellWidget(r, c, combo)
                elif c == 4:  # type (readonly)
                    item = QTableWidgetItem(val)
                    item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                    table.setItem(r, c, item)
                else:
                    table.setItem(r, c, QTableWidgetItem(str(val)))
        table.blockSignals(False)
        self._update_type_column(table)

    def _restore_pwr_table(self, rows: list):
        self.pwr_table.blockSignals(True)
        self.pwr_table.setRowCount(0)
        for row_data in rows:
            r = self.pwr_table.rowCount()
            self.pwr_table.insertRow(r)
            for c, val in enumerate(row_data):
                self.pwr_table.setItem(r, c, QTableWidgetItem(str(val)))
        self.pwr_table.blockSignals(False)
