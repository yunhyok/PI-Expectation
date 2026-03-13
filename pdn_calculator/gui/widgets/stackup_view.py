"""Stackup cross-section visualization widget."""

from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget


COLOR_METAL = QColor(100, 149, 237)      # cornflower blue
COLOR_DIELECTRIC = QColor(255, 200, 100) # amber
COLOR_GND = QColor(100, 200, 100)        # green
COLOR_PWR = QColor(255, 120, 120)        # red-ish


class StackupCrossSectionView(QWidget):
    """Draws a cross-section view of a stackup."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.layers = []  # list of dicts: name, thickness_mm, is_metal, is_gnd, is_pwr
        self.setMinimumHeight(120)

    def set_layers(self, layers: list[dict]):
        """Set layers to display. Each dict: name, thickness_mm, is_metal, is_gnd, is_pwr."""
        self.layers = layers
        self.update()

    def paintEvent(self, event):
        if not self.layers:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        w = self.width()
        h = self.height()
        margin_left = 10
        margin_right = 80  # space for labels
        margin_top = 5
        margin_bottom = 5
        draw_w = w - margin_left - margin_right
        draw_h = h - margin_top - margin_bottom

        total_thickness = sum(l["thickness_mm"] for l in self.layers)
        if total_thickness <= 0:
            return

        font = QFont("Arial", 8)
        painter.setFont(font)
        pen = QPen(Qt.black, 1)
        painter.setPen(pen)

        y = margin_top
        for layer in self.layers:
            frac = layer["thickness_mm"] / total_thickness
            layer_h = max(frac * draw_h, 4)  # min 4px

            if layer.get("is_gnd"):
                color = COLOR_GND
            elif layer.get("is_pwr"):
                color = COLOR_PWR
            elif layer.get("is_metal"):
                color = COLOR_METAL
            else:
                color = COLOR_DIELECTRIC

            rect = QRectF(margin_left, y, draw_w, layer_h)
            painter.fillRect(rect, color)
            painter.drawRect(rect)

            # Label
            label = f"{layer['name']} ({layer['thickness_mm']:.3g} mm)"
            painter.drawText(
                int(margin_left + draw_w + 5),
                int(y + layer_h / 2 + 4),
                label
            )

            y += layer_h

        painter.end()
