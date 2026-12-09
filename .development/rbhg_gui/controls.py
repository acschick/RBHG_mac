"""Controls require an explicit edit; hovering and scrolling never changes values."""

from PySide6 import QtWidgets as W


class NoWheel:
    def wheelEvent(self, event):
        event.ignore()  # Let the configuration page scroll instead.


class SpinBox(NoWheel, W.QSpinBox):
    pass


class DoubleSpinBox(NoWheel, W.QDoubleSpinBox):
    pass


class ComboBox(NoWheel, W.QComboBox):
    pass
