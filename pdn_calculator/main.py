"""Entry point for PDN Impedance Calculator GUI."""

import sys
from PySide6.QtWidgets import QApplication
from .gui.main_window import MainWindow


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("PDN Impedance Calculator")
    app.setOrganizationName("PDNCalc")
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
