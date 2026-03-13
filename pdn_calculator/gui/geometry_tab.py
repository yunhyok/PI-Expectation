"""Tab 2: Geometry & Via Configuration."""

import numpy as np
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox, QDoubleSpinBox, QGroupBox, QHBoxLayout, QLabel,
    QRadioButton, QScrollArea, QSpinBox, QVBoxLayout, QWidget, QGridLayout,
)

from ..substrate import substrate_dimensions


class GeometryTab(QWidget):
    data_changed = Signal()

    def __init__(self, settings: dict, parent=None):
        super().__init__(parent)
        self.settings = settings
        self._build_ui()
        self._apply_defaults()

    def _build_ui(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        layout = QVBoxLayout(container)

        # ── MLO Substrate ──
        mlo_sub = QGroupBox("MLO Substrate Shape")
        mlo_sub_lay = QGridLayout(mlo_sub)
        self.mlo_circle = QRadioButton("Circle")
        self.mlo_rect = QRadioButton("Rectangle")
        self.mlo_circle.setChecked(True)
        self.mlo_diameter = self._dspin(35.0, 1.0, 200.0, " mm", "Diameter")
        self.mlo_width = self._dspin(35.0, 1.0, 200.0, " mm", "Width")
        self.mlo_length = self._dspin(35.0, 1.0, 200.0, " mm", "Length")
        self.mlo_area = QLabel("")
        self.mlo_width.setEnabled(False)
        self.mlo_length.setEnabled(False)
        self.mlo_circle.toggled.connect(self._update_mlo_shape)
        mlo_sub_lay.addWidget(self.mlo_circle, 0, 0)
        mlo_sub_lay.addWidget(QLabel("Diameter:"), 0, 1)
        mlo_sub_lay.addWidget(self.mlo_diameter, 0, 2)
        mlo_sub_lay.addWidget(self.mlo_rect, 1, 0)
        mlo_sub_lay.addWidget(QLabel("Width:"), 1, 1)
        mlo_sub_lay.addWidget(self.mlo_width, 1, 2)
        mlo_sub_lay.addWidget(QLabel("Length:"), 1, 3)
        mlo_sub_lay.addWidget(self.mlo_length, 1, 4)
        mlo_sub_lay.addWidget(QLabel("Area:"), 2, 0)
        mlo_sub_lay.addWidget(self.mlo_area, 2, 1, 1, 4)
        layout.addWidget(mlo_sub)

        # ── PCB Substrate ──
        pcb_sub = QGroupBox("PCB Substrate Shape")
        pcb_sub_lay = QGridLayout(pcb_sub)
        self.pcb_circle = QRadioButton("Circle")
        self.pcb_rect = QRadioButton("Rectangle")
        self.pcb_circle.setChecked(True)
        self.pcb_diameter = self._dspin(45.0, 1.0, 300.0, " mm", "Diameter")
        self.pcb_width = self._dspin(45.0, 1.0, 300.0, " mm", "Width")
        self.pcb_length = self._dspin(45.0, 1.0, 300.0, " mm", "Length")
        self.pcb_area = QLabel("")
        self.pcb_width.setEnabled(False)
        self.pcb_length.setEnabled(False)
        self.pcb_circle.toggled.connect(self._update_pcb_shape)
        pcb_sub_lay.addWidget(self.pcb_circle, 0, 0)
        pcb_sub_lay.addWidget(QLabel("Diameter:"), 0, 1)
        pcb_sub_lay.addWidget(self.pcb_diameter, 0, 2)
        pcb_sub_lay.addWidget(self.pcb_rect, 1, 0)
        pcb_sub_lay.addWidget(QLabel("Width:"), 1, 1)
        pcb_sub_lay.addWidget(self.pcb_width, 1, 2)
        pcb_sub_lay.addWidget(QLabel("Length:"), 1, 3)
        pcb_sub_lay.addWidget(self.pcb_length, 1, 4)
        pcb_sub_lay.addWidget(QLabel("Area:"), 2, 0)
        pcb_sub_lay.addWidget(self.pcb_area, 2, 1, 1, 4)
        layout.addWidget(pcb_sub)

        # ── MLO Via Dimensions ──
        mlo_via = QGroupBox("MLO Via Dimensions")
        mlo_via_lay = QGridLayout(mlo_via)
        dv = self.settings.get("default_mlo_via", {})
        self.mlo_via_pad = self._dspin(dv.get("pad", 0.15), 0.01, 5.0, " mm")
        self.mlo_via_antipad = self._dspin(dv.get("antipad", 0.25), 0.01, 5.0, " mm")
        self.mlo_via_hole = self._dspin(dv.get("hole", 0.08), 0.01, 5.0, " mm")
        self.mlo_via_clearance = self._dspin(dv.get("clearance", 0.05), 0.0, 5.0, " mm")
        self.mlo_shield_top = QCheckBox("Shield Top")
        self.mlo_shield_top.setChecked(dv.get("shield_top", True))
        self.mlo_shield_bot = QCheckBox("Shield Bottom")
        self.mlo_shield_bot.setChecked(dv.get("shield_bottom", False))
        for i, (label, widget) in enumerate([
            ("Pad \u00D8:", self.mlo_via_pad), ("Antipad \u00D8:", self.mlo_via_antipad),
            ("Hole \u00D8:", self.mlo_via_hole), ("Clearance:", self.mlo_via_clearance),
        ]):
            mlo_via_lay.addWidget(QLabel(label), i, 0)
            mlo_via_lay.addWidget(widget, i, 1)
        mlo_via_lay.addWidget(self.mlo_shield_top, 0, 2)
        mlo_via_lay.addWidget(self.mlo_shield_bot, 1, 2)
        layout.addWidget(mlo_via)

        # ── PCB Via Dimensions ──
        pcb_via = QGroupBox("PCB Via Dimensions")
        pcb_via_lay = QGridLayout(pcb_via)
        dv2 = self.settings.get("default_pcb_via", {})
        self.pcb_via_pad = self._dspin(dv2.get("pad", 0.40), 0.01, 5.0, " mm")
        self.pcb_via_antipad = self._dspin(dv2.get("antipad", 0.65), 0.01, 5.0, " mm")
        self.pcb_via_hole = self._dspin(dv2.get("hole", 0.20), 0.01, 5.0, " mm")
        self.pcb_via_clearance = self._dspin(dv2.get("clearance", 0.10), 0.0, 5.0, " mm")
        self.pcb_shield_top = QCheckBox("Shield Top")
        self.pcb_shield_top.setChecked(dv2.get("shield_top", True))
        self.pcb_shield_bot = QCheckBox("Shield Bottom")
        self.pcb_shield_bot.setChecked(dv2.get("shield_bottom", True))
        for i, (label, widget) in enumerate([
            ("Pad \u00D8:", self.pcb_via_pad), ("Antipad \u00D8:", self.pcb_via_antipad),
            ("Hole \u00D8:", self.pcb_via_hole), ("Clearance:", self.pcb_via_clearance),
        ]):
            pcb_via_lay.addWidget(QLabel(label), i, 0)
            pcb_via_lay.addWidget(widget, i, 1)
        pcb_via_lay.addWidget(self.pcb_shield_top, 0, 2)
        pcb_via_lay.addWidget(self.pcb_shield_bot, 1, 2)
        layout.addWidget(pcb_via)

        # ── Bump Configuration ──
        bump_group = QGroupBox("Bump Configuration")
        bump_lay = QGridLayout(bump_group)
        self.bump_x_pitch = self._dspin(0.40, 0.01, 10.0, " mm")
        self.bump_y_pitch = self._dspin(0.40, 0.01, 10.0, " mm")
        self.pwr_bump_count = QSpinBox(); self.pwr_bump_count.setRange(1, 10000); self.pwr_bump_count.setValue(100)
        self.gnd_bump_count = QSpinBox(); self.gnd_bump_count.setRange(1, 10000); self.gnd_bump_count.setValue(100)
        for i, (label, widget) in enumerate([
            ("X Pitch:", self.bump_x_pitch), ("Y Pitch:", self.bump_y_pitch),
            ("PWR Bump Count:", self.pwr_bump_count), ("GND Bump Count:", self.gnd_bump_count),
        ]):
            bump_lay.addWidget(QLabel(label), i, 0)
            bump_lay.addWidget(widget, i, 1)
        layout.addWidget(bump_group)

        # ── LGA Configuration ──
        lga_group = QGroupBox("LGA Configuration")
        lga_lay = QGridLayout(lga_group)
        self.lga_x_pitch = self._dspin(0.80, 0.01, 10.0, " mm")
        self.lga_y_pitch = self._dspin(0.80, 0.01, 10.0, " mm")
        self.pwr_lga_count = QSpinBox(); self.pwr_lga_count.setRange(1, 10000); self.pwr_lga_count.setValue(50)
        self.gnd_lga_count = QSpinBox(); self.gnd_lga_count.setRange(1, 10000); self.gnd_lga_count.setValue(50)
        self.lga_ball_height = self._dspin(0.30, 0.01, 5.0, " mm", "Ball Height")
        self.lga_ball_diameter = self._dspin(0.30, 0.01, 5.0, " mm", "Ball Diameter")
        for i, (label, widget) in enumerate([
            ("X Pitch:", self.lga_x_pitch), ("Y Pitch:", self.lga_y_pitch),
            ("PWR LGA Count:", self.pwr_lga_count), ("GND LGA Count:", self.gnd_lga_count),
            ("Ball Height:", self.lga_ball_height), ("Ball Diameter:", self.lga_ball_diameter),
        ]):
            lga_lay.addWidget(QLabel(label), i, 0)
            lga_lay.addWidget(widget, i, 1)
        layout.addWidget(lga_group)

        # ── Via Count Per Component ──
        vc_group = QGroupBox("Via Count Per Component")
        vc_lay = QGridLayout(vc_group)
        self.via_per_bump = self._dspin(1.0, 0.1, 20.0, "")
        self.via_per_decap = self._dspin(2.0, 0.1, 50.0, "")
        self.extra_gnd_vias = self._dspin(0.0, 0.0, 1000.0, "")
        for i, (label, widget) in enumerate([
            ("VIA per Bump:", self.via_per_bump),
            ("VIA per Decap:", self.via_per_decap),
            ("Extra GND VIAs:", self.extra_gnd_vias),
        ]):
            vc_lay.addWidget(QLabel(label), i, 0)
            vc_lay.addWidget(widget, i, 1)
        layout.addWidget(vc_group)

        layout.addStretch()
        scroll.setWidget(container)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

        # Connect all spinboxes to data_changed
        for w in self.findChildren(QDoubleSpinBox):
            w.valueChanged.connect(self._emit_changed)
        for w in self.findChildren(QSpinBox):
            w.valueChanged.connect(self._emit_changed)
        for w in self.findChildren(QRadioButton):
            w.toggled.connect(self._emit_changed)

    def _emit_changed(self):
        self._update_areas()
        self.data_changed.emit()

    def _dspin(self, value, minimum, maximum, suffix, tooltip=""):
        s = QDoubleSpinBox()
        s.setRange(minimum, maximum)
        s.setDecimals(4)
        s.setValue(value)
        s.setSuffix(suffix)
        if tooltip:
            s.setToolTip(tooltip)
        return s

    def _apply_defaults(self):
        ms = self.settings.get("default_mlo_substrate", {})
        if ms.get("shape") == "rectangle":
            self.mlo_rect.setChecked(True)
        ps = self.settings.get("default_pcb_substrate", {})
        if ps.get("shape") == "rectangle":
            self.pcb_rect.setChecked(True)
        self._update_areas()

    def _update_mlo_shape(self):
        is_circle = self.mlo_circle.isChecked()
        self.mlo_diameter.setEnabled(is_circle)
        self.mlo_width.setEnabled(not is_circle)
        self.mlo_length.setEnabled(not is_circle)
        self._update_areas()

    def _update_pcb_shape(self):
        is_circle = self.pcb_circle.isChecked()
        self.pcb_diameter.setEnabled(is_circle)
        self.pcb_width.setEnabled(not is_circle)
        self.pcb_length.setEnabled(not is_circle)
        self._update_areas()

    def _update_areas(self):
        try:
            _, _, a = self.get_substrate_dims('mlo')
            self.mlo_area.setText(f"{a * 1e6:.1f} mm\u00B2")
        except Exception:
            self.mlo_area.setText("?")
        try:
            _, _, a = self.get_substrate_dims('pcb')
            self.pcb_area.setText(f"{a * 1e6:.1f} mm\u00B2")
        except Exception:
            self.pcb_area.setText("?")

    # ── Public data access ───────────────────────────────
    def get_substrate_dims(self, domain: str) -> tuple:
        """Returns (W_eff, L_eff, area) in [m]."""
        if domain == 'mlo':
            if self.mlo_circle.isChecked():
                return substrate_dimensions('circle', diameter=self.mlo_diameter.value())
            else:
                return substrate_dimensions('rectangle',
                    width=self.mlo_width.value(), length=self.mlo_length.value())
        else:
            if self.pcb_circle.isChecked():
                return substrate_dimensions('circle', diameter=self.pcb_diameter.value())
            else:
                return substrate_dimensions('rectangle',
                    width=self.pcb_width.value(), length=self.pcb_length.value())

    def get_via_params(self, domain: str) -> dict:
        """Return via parameters in mm."""
        if domain == 'mlo':
            return {
                "pad": self.mlo_via_pad.value(),
                "antipad": self.mlo_via_antipad.value(),
                "hole": self.mlo_via_hole.value(),
                "clearance": self.mlo_via_clearance.value(),
                "shield_top": self.mlo_shield_top.isChecked(),
                "shield_bottom": self.mlo_shield_bot.isChecked(),
            }
        else:
            return {
                "pad": self.pcb_via_pad.value(),
                "antipad": self.pcb_via_antipad.value(),
                "hole": self.pcb_via_hole.value(),
                "clearance": self.pcb_via_clearance.value(),
                "shield_top": self.pcb_shield_top.isChecked(),
                "shield_bottom": self.pcb_shield_bot.isChecked(),
            }

    def get_lga_params(self) -> dict:
        """Return LGA parameters in mm."""
        return {
            "x_pitch": self.lga_x_pitch.value(),
            "y_pitch": self.lga_y_pitch.value(),
            "pwr_count": self.pwr_lga_count.value(),
            "gnd_count": self.gnd_lga_count.value(),
            "ball_height": self.lga_ball_height.value(),
            "ball_diameter": self.lga_ball_diameter.value(),
        }

    def get_state(self) -> dict:
        return {
            "mlo_substrate": {
                "shape": "circle" if self.mlo_circle.isChecked() else "rectangle",
                "diameter": self.mlo_diameter.value(),
                "width": self.mlo_width.value(), "length": self.mlo_length.value(),
            },
            "pcb_substrate": {
                "shape": "circle" if self.pcb_circle.isChecked() else "rectangle",
                "diameter": self.pcb_diameter.value(),
                "width": self.pcb_width.value(), "length": self.pcb_length.value(),
            },
            "mlo_via": self.get_via_params('mlo'),
            "pcb_via": self.get_via_params('pcb'),
            "bump": {
                "x_pitch": self.bump_x_pitch.value(),
                "y_pitch": self.bump_y_pitch.value(),
                "pwr_count": self.pwr_bump_count.value(),
                "gnd_count": self.gnd_bump_count.value(),
            },
            "lga": self.get_lga_params(),
            "via_per_bump": self.via_per_bump.value(),
            "via_per_decap": self.via_per_decap.value(),
            "extra_gnd_vias": self.extra_gnd_vias.value(),
        }

    def set_state(self, state: dict):
        """Restore tab state from project data."""
        ms = state.get("mlo_substrate", {})
        if ms.get("shape") == "rectangle":
            self.mlo_rect.setChecked(True)
        else:
            self.mlo_circle.setChecked(True)
        self.mlo_diameter.setValue(ms.get("diameter", 35.0))
        self.mlo_width.setValue(ms.get("width", 35.0))
        self.mlo_length.setValue(ms.get("length", 35.0))

        ps = state.get("pcb_substrate", {})
        if ps.get("shape") == "rectangle":
            self.pcb_rect.setChecked(True)
        else:
            self.pcb_circle.setChecked(True)
        self.pcb_diameter.setValue(ps.get("diameter", 45.0))
        self.pcb_width.setValue(ps.get("width", 45.0))
        self.pcb_length.setValue(ps.get("length", 45.0))

        mv = state.get("mlo_via", {})
        self.mlo_via_pad.setValue(mv.get("pad", 0.15))
        self.mlo_via_antipad.setValue(mv.get("antipad", 0.25))
        self.mlo_via_hole.setValue(mv.get("hole", 0.08))
        self.mlo_via_clearance.setValue(mv.get("clearance", 0.05))
        self.mlo_shield_top.setChecked(mv.get("shield_top", True))
        self.mlo_shield_bot.setChecked(mv.get("shield_bottom", False))

        pv = state.get("pcb_via", {})
        self.pcb_via_pad.setValue(pv.get("pad", 0.40))
        self.pcb_via_antipad.setValue(pv.get("antipad", 0.65))
        self.pcb_via_hole.setValue(pv.get("hole", 0.20))
        self.pcb_via_clearance.setValue(pv.get("clearance", 0.10))
        self.pcb_shield_top.setChecked(pv.get("shield_top", True))
        self.pcb_shield_bot.setChecked(pv.get("shield_bottom", True))

        bp = state.get("bump", {})
        self.bump_x_pitch.setValue(bp.get("x_pitch", 0.40))
        self.bump_y_pitch.setValue(bp.get("y_pitch", 0.40))
        self.pwr_bump_count.setValue(bp.get("pwr_count", 100))
        self.gnd_bump_count.setValue(bp.get("gnd_count", 100))

        lp = state.get("lga", {})
        self.lga_x_pitch.setValue(lp.get("x_pitch", 0.80))
        self.lga_y_pitch.setValue(lp.get("y_pitch", 0.80))
        self.pwr_lga_count.setValue(lp.get("pwr_count", 50))
        self.gnd_lga_count.setValue(lp.get("gnd_count", 50))
        self.lga_ball_height.setValue(lp.get("ball_height", 0.30))
        self.lga_ball_diameter.setValue(lp.get("ball_diameter", 0.30))

        self.via_per_bump.setValue(state.get("via_per_bump", 1.0))
        self.via_per_decap.setValue(state.get("via_per_decap", 2.0))
        self.extra_gnd_vias.setValue(state.get("extra_gnd_vias", 0.0))
        self._update_areas()
