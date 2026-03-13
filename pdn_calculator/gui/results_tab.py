"""Tab 5: Results — Plots, tables, export."""

import csv
from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QFileDialog, QGroupBox, QHBoxLayout, QHeaderView, QLabel,
    QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
    QWidget,
)

from ..pdn_network import z_to_s11
from .widgets.mpl_canvas import PlotWidget

try:
    import skrf
    HAS_SKRF = True
except ImportError:
    HAS_SKRF = False


class ResultsTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.results = {}  # label → result dict
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        # ── Curve toggles ──
        toggle_group = QGroupBox("Curve Visibility")
        self.toggle_layout = QHBoxLayout(toggle_group)
        self.toggle_layout.addWidget(QLabel("No results yet."))
        layout.addWidget(toggle_group)

        # ── Primary plot: |Z11| ──
        self.z_plot = PlotWidget(self, width=9, height=4)
        layout.addWidget(self.z_plot, 2)

        # ── Secondary plot: S11 [dB] ──
        self.s_plot = PlotWidget(self, width=9, height=3)
        layout.addWidget(self.s_plot, 1)

        # ── Summary table ──
        summary_group = QGroupBox("Summary: |Z11| at Key Frequencies")
        summary_lay = QVBoxLayout(summary_group)
        self.summary_table = QTableWidget(0, 4)
        self.summary_table.setHorizontalHeaderLabels([
            "Curve", "|Z11| @ 1 MHz", "|Z11| @ 10 MHz", "|Z11| @ 100 MHz"
        ])
        self.summary_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        summary_lay.addWidget(self.summary_table)
        layout.addWidget(summary_group)

        # ── Export buttons ──
        export_lay = QHBoxLayout()
        btn_csv = QPushButton("Export CSV")
        btn_csv.clicked.connect(self._export_csv)
        btn_s1p = QPushButton("Export Touchstone (.s1p)")
        btn_s1p.clicked.connect(self._export_s1p)
        btn_png = QPushButton("Export Plot (PNG)")
        btn_png.clicked.connect(self._export_png)
        export_lay.addWidget(btn_csv)
        export_lay.addWidget(btn_s1p)
        export_lay.addWidget(btn_png)
        export_lay.addStretch()
        layout.addLayout(export_lay)

    def add_result(self, result: dict):
        """Add or update a result curve."""
        label = result["label"]
        self.results[label] = result
        self._rebuild_toggles()
        self._update_plots()
        self._update_summary()

    def _rebuild_toggles(self):
        # Clear existing toggles
        while self.toggle_layout.count():
            item = self.toggle_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        for label in self.results:
            cb = QCheckBox(label)
            cb.setChecked(True)
            cb.toggled.connect(self._update_plots)
            self.toggle_layout.addWidget(cb)
        self.toggle_layout.addStretch()

    def _visible_results(self) -> list[dict]:
        """Get list of currently visible result dicts."""
        visible = []
        for i in range(self.toggle_layout.count()):
            item = self.toggle_layout.itemAt(i)
            w = item.widget() if item else None
            if isinstance(w, QCheckBox) and w.isChecked():
                label = w.text()
                if label in self.results:
                    visible.append(self.results[label])
        return visible

    def _update_plots(self):
        visible = self._visible_results()

        # |Z11| plot
        self.z_plot.clear()
        ax = self.z_plot.ax
        colors = ['#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd']
        for i, r in enumerate(visible):
            color = colors[i % len(colors)]
            freq_mhz = r["freq"] / 1e6
            z_mag = np.abs(r["z11"])
            ax.loglog(freq_mhz, z_mag, color=color,
                      linewidth=1.5, label=r["label"])

            # Annotate resonance peaks (local maxima in |Z11|)
            self._annotate_resonances(ax, freq_mhz, z_mag, color)

        ax.set_xlabel('Frequency [MHz]')
        ax.set_ylabel('|Z11| [\u03A9]')
        ax.set_title('PDN Impedance |Z11|')
        ax.grid(True, which='both', alpha=0.3)

        # Add frequency markers at 1, 10, 100, 1000 MHz
        for f_marker in [1, 10, 100, 1000]:
            ax.axvline(x=f_marker, color='gray', linestyle=':', alpha=0.4, linewidth=0.8)

        if visible:
            ax.legend(fontsize=9)
        self.z_plot.draw()

        # S11 plot
        self.s_plot.clear()
        ax2 = self.s_plot.ax
        for i, r in enumerate(visible):
            color = colors[i % len(colors)]
            freq_mhz = r["freq"] / 1e6
            s11_db = 20 * np.log10(np.abs(r["s11"]) + 1e-30)
            ax2.semilogx(freq_mhz, s11_db, color=color,
                         linewidth=1.5, label=r["label"])
        ax2.set_xlabel('Frequency [MHz]')
        ax2.set_ylabel('S11 [dB]')
        ax2.set_title('S11 (Z0 = 1 \u03A9)')
        ax2.grid(True, which='both', alpha=0.3)

        for f_marker in [1, 10, 100, 1000]:
            ax2.axvline(x=f_marker, color='gray', linestyle=':', alpha=0.4, linewidth=0.8)

        if visible:
            ax2.legend(fontsize=9)
        self.s_plot.draw()

    @staticmethod
    def _annotate_resonances(ax, freq_mhz, z_mag, color):
        """Mark local maxima (anti-resonances) on the Z11 plot."""
        if len(z_mag) < 5:
            return
        # Find local maxima (peaks) using simple comparison
        for i in range(2, len(z_mag) - 2):
            if (z_mag[i] > z_mag[i-1] and z_mag[i] > z_mag[i+1] and
                    z_mag[i] > z_mag[i-2] and z_mag[i] > z_mag[i+2]):
                ax.annotate(
                    f'{freq_mhz[i]:.1f} MHz\n{z_mag[i]:.3g} \u03A9',
                    xy=(freq_mhz[i], z_mag[i]),
                    fontsize=7, color=color, alpha=0.8,
                    textcoords='offset points', xytext=(5, 5),
                    arrowprops=dict(arrowstyle='->', color=color, alpha=0.5, lw=0.8),
                )

    def _update_summary(self):
        self.summary_table.setRowCount(0)
        ref_freqs = [1e6, 10e6, 100e6]
        for label, r in self.results.items():
            row = self.summary_table.rowCount()
            self.summary_table.insertRow(row)
            self.summary_table.setItem(row, 0, QTableWidgetItem(label))
            z_mag = np.abs(r["z11"])
            freq = r["freq"]
            for col, f_ref in enumerate(ref_freqs):
                idx = np.argmin(np.abs(freq - f_ref))
                val = z_mag[idx]
                self.summary_table.setItem(
                    row, col + 1,
                    QTableWidgetItem(f"{val:.4g} \u03A9"))

    def _export_csv(self):
        if not self.results:
            QMessageBox.information(self, "Info", "No results to export.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export CSV", "pdn_results.csv", "CSV Files (*.csv)")
        if not path:
            return
        # Use first result for now
        r = list(self.results.values())[0]
        freq = r["freq"]
        z11 = r["z11"]
        s11 = r["s11"]
        with open(path, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(["freq_Hz", "Z11_mag_ohm", "Z11_phase_deg",
                             "S11_mag_dB", "S11_phase_deg"])
            for i in range(len(freq)):
                z_mag = np.abs(z11[i])
                z_phase = np.degrees(np.angle(z11[i]))
                s_mag = 20 * np.log10(np.abs(s11[i]) + 1e-30)
                s_phase = np.degrees(np.angle(s11[i]))
                writer.writerow([f"{freq[i]:.6g}", f"{z_mag:.6g}", f"{z_phase:.4f}",
                                 f"{s_mag:.4f}", f"{s_phase:.4f}"])
        self._show_status(f"CSV saved: {path}")

    def _export_s1p(self):
        if not self.results:
            QMessageBox.information(self, "Info", "No results to export.")
            return
        if not HAS_SKRF:
            QMessageBox.warning(self, "Warning", "scikit-rf required for Touchstone export.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Touchstone", "pdn_result.s1p", "Touchstone (*.s1p)")
        if not path:
            return
        r = list(self.results.values())[0]
        freq = r["freq"]
        s11 = r["s11"]
        # Build 1-port Network
        s_data = s11.reshape(-1, 1, 1)
        ntwk = skrf.Network(frequency=skrf.Frequency.from_f(freq, unit='hz'),
                            s=s_data, z0=1.0)
        ntwk.write_touchstone(path)
        self._show_status(f"Touchstone saved: {path}")

    def _export_png(self):
        if not self.results:
            QMessageBox.information(self, "Info", "No results to export.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Plot", "pdn_z11.png", "PNG Images (*.png)")
        if not path:
            return
        self.z_plot.fig.savefig(path, dpi=150, bbox_inches='tight')
        self._show_status(f"Plot saved: {path}")

    def _show_status(self, msg):
        QMessageBox.information(self, "Export", msg)
