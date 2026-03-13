"""Matplotlib canvas widget for embedding plots in PySide6."""

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtWidgets import QVBoxLayout, QWidget, QLabel
from PySide6.QtCore import Qt


class MplCanvas(FigureCanvasQTAgg):
    def __init__(self, parent=None, width=8, height=5):
        self.fig = Figure(figsize=(width, height), tight_layout=True)
        self.ax = self.fig.add_subplot(111)
        super().__init__(self.fig)

    def clear(self):
        self.fig.clear()
        self.ax = self.fig.add_subplot(111)
        self.draw()


class PlotWidget(QWidget):
    """Reusable plot widget with toolbar and cursor readout."""

    def __init__(self, parent=None, width=8, height=5):
        super().__init__(parent)
        self.canvas = MplCanvas(self, width=width, height=height)
        self.toolbar = NavigationToolbar2QT(self.canvas, self)
        self.cursor_label = QLabel("")
        self.cursor_label.setAlignment(Qt.AlignRight)
        self.cursor_label.setStyleSheet("font-size: 11px; color: #666;")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.toolbar)
        layout.addWidget(self.canvas, 1)
        layout.addWidget(self.cursor_label)

        self.canvas.mpl_connect('motion_notify_event', self._on_mouse_move)

    def _on_mouse_move(self, event):
        if event.inaxes:
            self.cursor_label.setText(
                f"f = {event.xdata:.4g} MHz,  |Z| = {event.ydata:.4g} \u03A9"
            )
        else:
            self.cursor_label.setText("")

    @property
    def ax(self):
        return self.canvas.ax

    @property
    def fig(self):
        return self.canvas.fig

    def clear(self):
        self.canvas.clear()

    def draw(self):
        self.canvas.draw()
