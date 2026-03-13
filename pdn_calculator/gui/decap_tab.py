"""Tab 3: Decap Configuration."""

from pathlib import Path

import numpy as np
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox, QDoubleSpinBox, QFileDialog, QGroupBox, QHBoxLayout,
    QHeaderView, QLabel, QPushButton, QSpinBox, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from ..cap_model import parse_spice_subckt, spice_to_impedance, s2p_to_impedance
from .widgets.mpl_canvas import PlotWidget


class DecapTab(QWidget):
    data_changed = Signal()

    def __init__(self, settings: dict, parent=None):
        super().__init__(parent)
        self.settings = settings
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        # ── MLO Decap Groups ──
        mlo_group = QGroupBox("MLO Decap Groups")
        mlo_lay = QVBoxLayout(mlo_group)
        self.mlo_decap_table = self._make_decap_table()
        mlo_btn = QHBoxLayout()
        b_add = QPushButton("Add Group")
        b_add.clicked.connect(lambda: self._add_decap_row(self.mlo_decap_table, 'Top'))
        b_rem = QPushButton("Remove")
        b_rem.clicked.connect(lambda: self._remove_decap_row(self.mlo_decap_table))
        mlo_btn.addWidget(b_add)
        mlo_btn.addWidget(b_rem)
        mlo_btn.addStretch()
        mlo_lay.addLayout(mlo_btn)
        mlo_lay.addWidget(self.mlo_decap_table)
        layout.addWidget(mlo_group)

        # ── PCB Decap Groups ──
        pcb_group = QGroupBox("PCB Decap Groups")
        pcb_lay = QVBoxLayout(pcb_group)
        self.pcb_decap_table = self._make_decap_table()
        pcb_btn = QHBoxLayout()
        b_add2 = QPushButton("Add Group")
        b_add2.clicked.connect(lambda: self._add_decap_row(self.pcb_decap_table, 'Bottom'))
        b_rem2 = QPushButton("Remove")
        b_rem2.clicked.connect(lambda: self._remove_decap_row(self.pcb_decap_table))
        pcb_btn.addWidget(b_add2)
        pcb_btn.addWidget(b_rem2)
        pcb_btn.addStretch()
        pcb_lay.addLayout(pcb_btn)
        pcb_lay.addWidget(self.pcb_decap_table)
        layout.addWidget(pcb_group)

        # ── PCB Bulk Cap ──
        bulk_group = QGroupBox("PCB Bulk Capacitor")
        bulk_lay = QHBoxLayout(bulk_group)
        self.bulk_model_label = QLabel("No model")
        self.bulk_model_path = ""
        btn_bulk = QPushButton("Browse...")
        btn_bulk.clicked.connect(self._browse_bulk_model)
        self.bulk_count = QSpinBox()
        self.bulk_count.setRange(0, 100)
        self.bulk_count.setValue(0)
        self.bulk_via_count = QDoubleSpinBox()
        self.bulk_via_count.setRange(0.1, 50.0)
        self.bulk_via_count.setValue(2.0)
        bulk_lay.addWidget(QLabel("Model:"))
        bulk_lay.addWidget(self.bulk_model_label, 1)
        bulk_lay.addWidget(btn_bulk)
        bulk_lay.addWidget(QLabel("Count:"))
        bulk_lay.addWidget(self.bulk_count)
        bulk_lay.addWidget(QLabel("VIAs:"))
        bulk_lay.addWidget(self.bulk_via_count)
        layout.addWidget(bulk_group)

        # ── Cap Model Preview ──
        preview_group = QGroupBox("Cap Model Preview")
        preview_lay = QVBoxLayout(preview_group)
        self.preview_plot = PlotWidget(self, width=6, height=3)
        preview_lay.addWidget(self.preview_plot)
        layout.addWidget(preview_group)

    def _make_decap_table(self) -> QTableWidget:
        # Columns: Group#, Model File, Count, Avg Distance(mm), VIA Count, Mounting Side
        t = QTableWidget(0, 6)
        t.setHorizontalHeaderLabels([
            "Group #", "Model File", "Count", "Avg Distance (mm)",
            "VIA Count", "Mounting Side"
        ])
        t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        t.cellClicked.connect(self._on_cell_clicked)
        return t

    def _add_decap_row(self, table: QTableWidget, default_side: str):
        r = table.rowCount()
        table.insertRow(r)
        table.setItem(r, 0, QTableWidgetItem(str(r + 1)))

        # Model file — click to browse
        table.setItem(r, 1, QTableWidgetItem("(click to browse)"))
        table.setItem(r, 2, QTableWidgetItem("10"))
        table.setItem(r, 3, QTableWidgetItem("5.0"))
        table.setItem(r, 4, QTableWidgetItem("2.0"))

        combo = QComboBox()
        combo.addItems(["Top", "Bottom"])
        combo.setCurrentText(default_side)
        table.setCellWidget(r, 5, combo)
        self.data_changed.emit()

    def _remove_decap_row(self, table: QTableWidget):
        row = table.currentRow()
        if row >= 0:
            table.removeRow(row)
            # Renumber
            for r in range(table.rowCount()):
                item = table.item(r, 0)
                if item:
                    item.setText(str(r + 1))
            self.data_changed.emit()

    def _on_cell_clicked(self, row, col):
        table = self.sender()
        if col == 1:
            path, _ = QFileDialog.getOpenFileName(
                self, "Select Cap Model", "",
                "Cap Models (*.cir *.sp *.lib *.s2p *.S2P);;All Files (*)")
            if path:
                table.setItem(row, 1, QTableWidgetItem(path))
                self._preview_model(path)
                self.data_changed.emit()

    def _browse_bulk_model(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Bulk Cap Model", "",
            "Cap Models (*.cir *.sp *.lib *.s2p *.S2P);;All Files (*)")
        if path:
            self.bulk_model_path = path
            self.bulk_model_label.setText(Path(path).name)
            self._preview_model(path)
            self.data_changed.emit()

    def _preview_model(self, filepath: str):
        """Show cap impedance preview plot."""
        try:
            freq = np.logspace(4, 10, 500)
            p = Path(filepath)
            if p.suffix.lower() == '.s2p':
                Z = s2p_to_impedance(filepath, freq)
            else:
                subckt = parse_spice_subckt(filepath)
                Z = spice_to_impedance(subckt.elements, freq)

            ax = self.preview_plot.ax
            self.preview_plot.clear()
            ax = self.preview_plot.ax
            ax.loglog(freq, np.abs(Z), 'b-', linewidth=1.5)
            ax.set_xlabel('Frequency [Hz]')
            ax.set_ylabel('|Z| [\u03A9]')
            ax.set_title(f'Cap Model: {p.name}')
            ax.grid(True, which='both', alpha=0.3)
            self.preview_plot.draw()
        except Exception as e:
            self.preview_plot.clear()
            self.preview_plot.ax.text(0.5, 0.5, f"Error: {e}",
                transform=self.preview_plot.ax.transAxes, ha='center')
            self.preview_plot.draw()

    # ── Public data access ───────────────────────────────
    def get_decap_groups(self, domain: str) -> list[dict]:
        """Return list of decap group dicts for a domain."""
        table = self.mlo_decap_table if domain == 'mlo' else self.pcb_decap_table
        groups = []
        for r in range(table.rowCount()):
            try:
                model_path = table.item(r, 1).text() if table.item(r, 1) else ""
                count = int(table.item(r, 2).text()) if table.item(r, 2) else 0
                avg_dist = float(table.item(r, 3).text()) if table.item(r, 3) else 0
                via_count = float(table.item(r, 4).text()) if table.item(r, 4) else 0
                combo = table.cellWidget(r, 5)
                side = combo.currentText() if combo else "Top"
                if model_path and model_path != "(click to browse)" and count > 0:
                    groups.append({
                        "model_path": model_path,
                        "count": count,
                        "avg_distance_mm": avg_dist,
                        "via_count": via_count,
                        "mounting_side": side,
                    })
            except (ValueError, AttributeError):
                continue
        return groups

    def get_bulk_cap(self) -> dict | None:
        if self.bulk_model_path and self.bulk_count.value() > 0:
            return {
                "model_path": self.bulk_model_path,
                "count": self.bulk_count.value(),
                "via_count": self.bulk_via_count.value(),
            }
        return None

    def get_state(self) -> dict:
        def _table_data(table):
            rows = []
            for r in range(table.rowCount()):
                row = []
                for c in range(table.columnCount()):
                    if c == 5:
                        w = table.cellWidget(r, c)
                        row.append(w.currentText() if w else "Top")
                    else:
                        item = table.item(r, c)
                        row.append(item.text() if item else "")
                rows.append(row)
            return rows
        return {
            "mlo_decaps": _table_data(self.mlo_decap_table),
            "pcb_decaps": _table_data(self.pcb_decap_table),
            "bulk_model": self.bulk_model_path,
            "bulk_count": self.bulk_count.value(),
            "bulk_via_count": self.bulk_via_count.value(),
        }

    def set_state(self, state: dict):
        """Restore tab state from project data."""
        self._restore_decap_table(self.mlo_decap_table, state.get("mlo_decaps", []))
        self._restore_decap_table(self.pcb_decap_table, state.get("pcb_decaps", []))
        self.bulk_model_path = state.get("bulk_model", "")
        if self.bulk_model_path:
            self.bulk_model_label.setText(Path(self.bulk_model_path).name)
        else:
            self.bulk_model_label.setText("No model")
        self.bulk_count.setValue(state.get("bulk_count", 0))
        self.bulk_via_count.setValue(state.get("bulk_via_count", 2.0))

    def _restore_decap_table(self, table: QTableWidget, rows: list):
        table.blockSignals(True)
        table.setRowCount(0)
        for row_data in rows:
            r = table.rowCount()
            table.insertRow(r)
            for c, val in enumerate(row_data):
                if c == 5:  # mounting side combo
                    combo = QComboBox()
                    combo.addItems(["Top", "Bottom"])
                    combo.setCurrentText(str(val))
                    table.setCellWidget(r, c, combo)
                else:
                    table.setItem(r, c, QTableWidgetItem(str(val)))
        table.blockSignals(False)
