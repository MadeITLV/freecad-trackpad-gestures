# SPDX-License-Identifier: LGPL-2.1-or-later
"""Preferences > Trackpad Navigation page."""

try:
    from PySide import QtCore, QtGui, QtWidgets
except ImportError:
    from PySide import QtCore, QtGui
    QtWidgets = QtGui

import TrackpadNavCore as Core

MOD_ROWS = (
    ("ActionNone", "Two-finger scroll"),
    ("ActionShift", "Shift + scroll"),
    ("ActionOption", "Option (\u2325) + scroll"),
    ("ActionCmd", "Cmd (\u2318) + scroll"),
    ("ActionControl", "Control (\u2303) + scroll"),
)

CHECKS = (
    ("PinchZoom", "Pinch to zoom"),
    ("ZoomAtCursor", "Zoom toward the pointer"),
    ("SmartZoomFitAll", "Two-finger double tap fits all"),
    ("Momentum", "Keep moving after fingers lift (inertia)"),
    ("OrbitAroundSelection", "Orbit and twist around the selection, when there is one"),
    ("MouseWheelToFreeCAD", "Leave real mouse wheels to FreeCAD"),
)

INVERTS = (
    ("InvertPanX", "Pan horizontal"),
    ("InvertPanY", "Pan vertical"),
    ("InvertOrbitX", "Orbit horizontal"),
    ("InvertOrbitY", "Orbit vertical"),
    ("InvertZoom", "Zoom"),
    ("InvertRoll", "Roll"),
)

SPEEDS = (
    ("PanSpeed", "Pan"),
    ("OrbitSpeed", "Orbit"),
    ("ZoomSpeed", "Scroll zoom"),
    ("PinchSpeed", "Pinch zoom"),
)


class TrackpadNavPreferencePage(object):

    def __init__(self, parent=None):
        self.form = QtWidgets.QWidget(parent)
        self.form.setWindowTitle("Trackpad Navigation")
        outer = QtWidgets.QVBoxLayout(self.form)

        self.enabled = QtWidgets.QCheckBox(
            "Use two-finger trackpad navigation in 3D views")
        outer.addWidget(self.enabled)

        # gesture mapping
        box = QtWidgets.QGroupBox("What two fingers do")
        form = QtWidgets.QFormLayout(box)
        self.preset = QtWidgets.QComboBox()
        for pid, plabel, _m in Core.PRESETS:
            self.preset.addItem(plabel, pid)
        self.preset.addItem("Custom", "custom")
        form.addRow("Preset", self.preset)
        self.combos = {}
        for key, label in MOD_ROWS:
            cb = QtWidgets.QComboBox()
            for act in Core.ACTIONS:
                cb.addItem(Core.ACTION_LABELS[act], act)
            self.combos[key] = cb
            form.addRow(label, cb)
            cb.currentIndexChanged.connect(self._sync_preset)
        self.preset.currentIndexChanged.connect(self._apply_preset)

        self.orbit_style = QtWidgets.QComboBox()
        self.orbit_style.addItem("Turntable (Z stays up, like Fusion 360 / SolidCraft)",
                                 "turntable")
        self.orbit_style.addItem("Free / trackball (no fixed up direction)",
                                 "trackball")
        form.addRow("Orbit style", self.orbit_style)

        self.orbit_pivot = QtWidgets.QComboBox()
        self.orbit_pivot.addItem("Center of the view", "center")
        self.orbit_pivot.addItem("World origin", "origin")
        self.orbit_pivot.addItem("Point under the pointer", "cursor")
        form.addRow("Orbit around", self.orbit_pivot)

        self.twist = QtWidgets.QComboBox()
        self.twist.addItem("Turn the model around Z (like SolidCraft)", "spin")
        self.twist.addItem("Roll the view about the line of sight", "roll")
        self.twist.addItem("Nothing", "off")
        form.addRow("Two-finger twist", self.twist)
        outer.addWidget(box)

        # gestures and behaviour
        box = QtWidgets.QGroupBox("Gestures")
        lay = QtWidgets.QVBoxLayout(box)
        self.checks = {}
        for key, label in CHECKS:
            c = QtWidgets.QCheckBox(label)
            self.checks[key] = c
            lay.addWidget(c)
        outer.addWidget(box)

        # speeds
        box = QtWidgets.QGroupBox("Speed (1.0 = default)")
        form = QtWidgets.QFormLayout(box)
        self.speeds = {}
        for key, label in SPEEDS:
            sp = QtWidgets.QDoubleSpinBox()
            sp.setRange(0.05, 10.0)
            sp.setSingleStep(0.1)
            sp.setDecimals(2)
            self.speeds[key] = sp
            form.addRow(label, sp)
        outer.addWidget(box)

        # inversions
        box = QtWidgets.QGroupBox("Reverse direction")
        grid = QtWidgets.QGridLayout(box)
        self.inverts = {}
        for i, (key, label) in enumerate(INVERTS):
            c = QtWidgets.QCheckBox(label)
            self.inverts[key] = c
            grid.addWidget(c, i // 2, i % 2)
        outer.addWidget(box)

        reset = QtWidgets.QPushButton("Restore defaults")
        reset.clicked.connect(self._restore_defaults)
        outer.addWidget(reset, 0, QtCore.Qt.AlignmentFlag.AlignLeft
                        if hasattr(QtCore.Qt, "AlignmentFlag")
                        else QtCore.Qt.AlignLeft)
        outer.addStretch(1)

    # ---- FreeCAD calls these --------------------------------------------

    def loadSettings(self):
        self._fill(Core.Settings())

    def saveSettings(self):
        values = {"Enabled": self.enabled.isChecked()}
        for key, cb in self.combos.items():
            values[key] = cb.currentData()
        values["OrbitStyle"] = self.orbit_style.currentData()
        values["OrbitPivot"] = self.orbit_pivot.currentData()
        values["TwistAction"] = self.twist.currentData()
        for key, c in self.checks.items():
            values[key] = c.isChecked()
        for key, c in self.inverts.items():
            values[key] = c.isChecked()
        for key, sp in self.speeds.items():
            values[key] = sp.value()
        Core.Settings.save(values)
        Core.reload_settings()

    # ---- helpers ---------------------------------------------------------

    def _fill(self, s):
        self.enabled.setChecked(s.Enabled)
        for key, cb in self.combos.items():
            idx = cb.findData(getattr(s, key))
            cb.setCurrentIndex(max(0, idx))
        self.orbit_style.setCurrentIndex(
            max(0, self.orbit_style.findData(s.OrbitStyle)))
        self.orbit_pivot.setCurrentIndex(
            max(0, self.orbit_pivot.findData(s.OrbitPivot)))
        self.twist.setCurrentIndex(max(0, self.twist.findData(s.TwistAction)))
        for key, c in self.checks.items():
            c.setChecked(getattr(s, key))
        for key, c in self.inverts.items():
            c.setChecked(getattr(s, key))
        for key, sp in self.speeds.items():
            sp.setValue(getattr(s, key))
        self._sync_preset()

    def _apply_preset(self, _index=None):
        pid = self.preset.currentData()
        for p, _label, mapping in Core.PRESETS:
            if p == pid:
                self._applying = True
                try:
                    for key, act in mapping.items():
                        cb = self.combos[key]
                        cb.setCurrentIndex(max(0, cb.findData(act)))
                finally:
                    self._applying = False

    def _sync_preset(self, _index=None):
        """Show which preset the current mapping matches, else Custom."""
        if getattr(self, "_applying", False):
            return
        current = dict((k, cb.currentData()) for k, cb in self.combos.items())
        target = "custom"
        for pid, _label, mapping in Core.PRESETS:
            if all(current.get(k) == v for k, v in mapping.items()):
                target = pid
                break
        self.preset.blockSignals(True)
        self.preset.setCurrentIndex(max(0, self.preset.findData(target)))
        self.preset.blockSignals(False)

    def _restore_defaults(self):
        class _D(object):
            pass
        d = _D()
        for key, (_kind, default) in Core.DEFAULTS.items():
            setattr(d, key, default)
        self._fill(d)
