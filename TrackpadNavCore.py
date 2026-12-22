# SPDX-License-Identifier: LGPL-2.1-or-later
"""TrackpadNav: Fusion 360 / SolidCraft style trackpad navigation for FreeCAD.

Two fingers always drive the 3D view; the left hand picks what they do:

    two-finger scroll            pan
    Shift + two-finger scroll    orbit
    Option + two-finger scroll   zoom
    Cmd + two-finger scroll      zoom
    pinch                        zoom toward the pointer
    two-finger twist             turn the model about Z (or roll the view)
    two-finger double tap        fit all

Every mapping is configurable under Preferences > Trackpad Navigation.

How it works: one event filter is installed on the QApplication. It looks
only at wheel and native-gesture events whose target is a FreeCAD 3D view,
moves the Coin camera directly and swallows the event, so FreeCAD's own
navigation style never sees it. Mouse clicks and real mouse wheels are left
alone, so every navigation style keeps working for mouse users.
"""

import math
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui

try:  # FreeCAD's PySide shim (0.21+), works for Qt5 and Qt6 builds
    from PySide import QtCore, QtGui, QtWidgets
except ImportError:  # very old shim
    from PySide import QtCore, QtGui
    QtWidgets = QtGui

import TrackpadNavMath as M

PARAM_PATH = "User parameter:BaseApp/Preferences/Mod/TrackpadNav"

ACTIONS = ("pan", "orbit", "zoom", "roll", "freecad")
ACTION_LABELS = {
    "pan": "Pan",
    "orbit": "Orbit",
    "zoom": "Zoom",
    "roll": "Roll (spin view)",
    "freecad": "Leave to FreeCAD",
}

# Ready-made mappings for plain / Shift / Option / Cmd / Control + scroll
PRESETS = (
    ("fusion", "Fusion 360 / SolidCraft (Shift orbits)",
     {"ActionNone": "pan", "ActionShift": "orbit", "ActionOption": "zoom",
      "ActionCmd": "zoom", "ActionControl": "freecad"}),
    ("blender", "Blender (plain scroll orbits, Shift pans)",
     {"ActionNone": "orbit", "ActionShift": "pan", "ActionOption": "zoom",
      "ActionCmd": "zoom", "ActionControl": "freecad"}),
)

TWIST_ACTIONS = ("spin", "roll", "off")
ORBIT_PIVOTS = ("center", "origin", "cursor")

# key -> (type, default)
DEFAULTS = {
    "Enabled": ("bool", True),
    # what a two-finger scroll does with each modifier held
    "ActionNone": ("str", "pan"),
    "ActionShift": ("str", "orbit"),
    "ActionOption": ("str", "zoom"),
    "ActionCmd": ("str", "zoom"),
    "ActionControl": ("str", "freecad"),
    # gestures
    "PinchZoom": ("bool", True),
    "TwistAction": ("str", "spin"),       # spin | roll | off
    "SmartZoomFitAll": ("bool", True),
    # behaviour
    "OrbitStyle": ("str", "turntable"),   # turntable | trackball
    "OrbitPivot": ("str", "center"),      # center | origin | cursor
    "OrbitAroundSelection": ("bool", False),
    "ZoomAtCursor": ("bool", True),
    "Momentum": ("bool", True),
    "MouseWheelToFreeCAD": ("bool", True),
    # speeds (1.0 = default feel)
    "PanSpeed": ("float", 1.0),
    "OrbitSpeed": ("float", 1.0),
    "ZoomSpeed": ("float", 1.0),
    "PinchSpeed": ("float", 1.0),
    # direction flips
    "InvertPanX": ("bool", False),
    "InvertPanY": ("bool", False),
    "InvertOrbitX": ("bool", False),
    "InvertOrbitY": ("bool", False),
    "InvertZoom": ("bool", False),
    "InvertRoll": ("bool", False),
    "Debug": ("bool", False),
}

ORBIT_DEG_PER_PX = 0.35      # at OrbitSpeed 1.0
ZOOM_PER_PX = 0.006          # at ZoomSpeed 1.0, exp(-dy * this)
ROLL_DEG_PER_PX = 0.3
WHEEL_NOTCH_PX = 20.0        # mouse wheel notch converted to pixels
GESTURE_GAP_S = 0.35         # pause that starts a new gesture


# --------------------------------------------------------------------------
# Qt5 / Qt6 compatibility helpers
# --------------------------------------------------------------------------

def _enum(owner, scoped, name):
    """owner.scoped.name (Qt6 style) or owner.name (Qt5 style), else None."""
    grp = getattr(owner, scoped, None)
    if grp is not None and hasattr(grp, name):
        return getattr(grp, name)
    return getattr(owner, name, None)


EV_WHEEL = _enum(QtCore.QEvent, "Type", "Wheel")
EV_NATIVE = _enum(QtCore.QEvent, "Type", "NativeGesture")
EV_GESTURE = _enum(QtCore.QEvent, "Type", "Gesture")
EV_SHOW = _enum(QtCore.QEvent, "Type", "Show")
EV_ENTER = _enum(QtCore.QEvent, "Type", "Enter")
EV_TYPES = tuple(t for t in (EV_WHEEL, EV_NATIVE, EV_GESTURE, EV_SHOW, EV_ENTER)
                 if t is not None)

GT_PINCH = _enum(QtCore.Qt, "GestureType", "PinchGesture")
GT_PAN = _enum(QtCore.Qt, "GestureType", "PanGesture")
PINCH_SCALE_CHANGED = _enum(QtWidgets.QPinchGesture, "ChangeFlag",
                            "ScaleFactorChanged")
PINCH_ROT_CHANGED = _enum(QtWidgets.QPinchGesture, "ChangeFlag",
                          "RotationAngleChanged")

MOD_SHIFT = _enum(QtCore.Qt, "KeyboardModifier", "ShiftModifier")
MOD_ALT = _enum(QtCore.Qt, "KeyboardModifier", "AltModifier")        # Option
MOD_CTRL = _enum(QtCore.Qt, "KeyboardModifier", "ControlModifier")   # Cmd on mac
MOD_META = _enum(QtCore.Qt, "KeyboardModifier", "MetaModifier")      # Ctrl on mac

PH_NONE = _enum(QtCore.Qt, "ScrollPhase", "NoScrollPhase")
PH_BEGIN = _enum(QtCore.Qt, "ScrollPhase", "ScrollBegin")
PH_MOMENTUM = _enum(QtCore.Qt, "ScrollPhase", "ScrollMomentum")

NG_ZOOM = _enum(QtCore.Qt, "NativeGestureType", "ZoomNativeGesture")
NG_ROTATE = _enum(QtCore.Qt, "NativeGestureType", "RotateNativeGesture")
NG_SMART = _enum(QtCore.Qt, "NativeGestureType", "SmartZoomNativeGesture")
NG_BEGIN = _enum(QtCore.Qt, "NativeGestureType", "BeginNativeGesture")
NG_END = _enum(QtCore.Qt, "NativeGestureType", "EndNativeGesture")

IS_MAC = QtCore.QSysInfo.productType() in ("osx", "macos")


def _has(mods, flag):
    if flag is None:
        return False
    try:
        return bool(mods & flag)
    except TypeError:
        return (int(mods) & int(flag)) != 0


def _event_pos(event):
    for name in ("position", "localPos", "posF", "pos"):
        fn = getattr(event, name, None)
        if fn is not None:
            try:
                p = fn()
                return (p.x(), p.y())
            except Exception:
                pass
    return None


def _cpp_ptr(obj):
    for modname in ("shiboken6", "shiboken2", "shiboken"):
        try:
            mod = __import__(modname)
            return mod.getCppPointer(obj)[0]
        except Exception:
            continue
    return id(obj)


# --------------------------------------------------------------------------
# settings
# --------------------------------------------------------------------------

class Settings(object):
    def __init__(self):
        self.reload()

    def reload(self):
        grp = App.ParamGet(PARAM_PATH)
        for key, (kind, default) in DEFAULTS.items():
            if kind == "bool":
                val = grp.GetBool(key, default)
            elif kind == "float":
                val = grp.GetFloat(key, default)
            else:
                val = grp.GetString(key, default)
            setattr(self, key, val)

    @staticmethod
    def save(values):
        grp = App.ParamGet(PARAM_PATH)
        for key, val in values.items():
            kind = DEFAULTS[key][0]
            if kind == "bool":
                grp.SetBool(key, bool(val))
            elif kind == "float":
                grp.SetFloat(key, float(val))
            else:
                grp.SetString(key, str(val))


# --------------------------------------------------------------------------
# camera bridge (Coin <-> CameraState)
# --------------------------------------------------------------------------

def _camera_node(view):
    """The view's Coin camera node.

    FreeCAD can only hand Coin nodes to Python once pivy is loaded, and it
    doesn't load pivy itself: without this import getCameraNode() raises
    "No SWIG wrapped library loaded" until something else (such as the Draft
    workbench) happens to import it.
    """
    from pivy import coin  # noqa: F401
    return view.getCameraNode()


def _read_camera(cam):
    from pivy import coin
    ortho = cam.getTypeId().isDerivedFrom(
        coin.SoOrthographicCamera.getClassTypeId())
    p = cam.position.getValue()
    q = cam.orientation.getValue().getValue()
    size = cam.height.getValue() if ortho else cam.heightAngle.getValue()
    return M.CameraState((p[0], p[1], p[2]), q, cam.focalDistance.getValue(),
                         size, ortho)


def _write_camera(cam, state):
    from pivy import coin
    cam.enableNotify(False)
    try:
        cam.position.setValue(coin.SbVec3f(*state.position))
        cam.orientation.setValue(coin.SbRotation(*state.orientation))
        cam.focalDistance.setValue(state.focal_distance)
        if state.orthographic:
            cam.height.setValue(state.size)
    finally:
        cam.enableNotify(True)
    cam.touch()


def _selection_center():
    """Center of the selection's bounding box in global coordinates, or None."""
    try:
        import Part
        bb = None
        for sel in Gui.Selection.getSelectionEx("", 0):
            subs = sel.SubElementNames or ("",)
            for sub in subs:
                try:
                    shp = Part.getShape(sel.Object, sub, needSubElement=True)
                except Exception:
                    continue
                if shp is None or shp.isNull():
                    continue
                b = shp.BoundBox
                if not b.isValid():
                    continue
                if bb is None:
                    bb = App.BoundBox(b)
                else:
                    bb.add(b)
        if bb is None:
            return None
        c = bb.Center
        return (c.x, c.y, c.z)
    except Exception:
        return None


# --------------------------------------------------------------------------
# event filter
# --------------------------------------------------------------------------

class TrackpadNavFilter(QtCore.QObject):

    def __init__(self, parent=None):
        super(TrackpadNavFilter, self).__init__(parent)
        self.settings = Settings()
        self._view_cache = {}
        self._last_t = 0.0
        self._last_mode = None
        self._pivot = None
        self._twist_pivot = None
        self._coast_stopped = False
        self._errors = 0
        self._ungrabbed = set()

    # ---- helpers ---------------------------------------------------------

    def _log(self, msg):
        if self.settings.Debug:
            App.Console.PrintMessage("TrackpadNav: %s\n" % msg)

    @staticmethod
    def _viewer_for(obj):
        """The View3DInventorViewer (a QGraphicsView) obj belongs to, if any.

        Events land on the viewer's viewport (its GL widget), so check the
        object itself and its parent.
        """
        w = obj
        for _ in range(2):
            if w is None or not isinstance(w, QtWidgets.QWidget):
                return None
            try:
                if (w.inherits("Gui::View3DInventorViewer")
                        or w.inherits("SIM::Coin3D::Quarter::QuarterWidget")):
                    return w
            except Exception:
                return None
            w = w.parentWidget()
        return None

    def _fc_view_for(self, viewer, fresh):
        """Map the Qt viewer widget to its FreeCAD View3DInventor."""
        key = _cpp_ptr(viewer)
        view = self._view_cache.get(key)
        if view is not None and not fresh:
            return view
        view = None
        try:
            for name in App.listDocuments():
                gdoc = Gui.getDocument(name)
                if gdoc is None:
                    continue
                for v in gdoc.mdiViewsOfType("Gui::View3DInventor"):
                    try:
                        if _cpp_ptr(v.graphicsView()) == key:
                            view = v
                            break
                    except Exception:
                        continue
                if view is not None:
                    break
        except Exception:
            view = None
        if view is None:
            try:
                av = Gui.ActiveDocument.ActiveView
                if hasattr(av, "getCameraNode"):
                    view = av
            except Exception:
                view = None
        self._view_cache = {key: view} if view is not None else {}
        return view

    def _scroll_mode(self, mods):
        s = self.settings
        if _has(mods, MOD_SHIFT):
            return s.ActionShift
        if _has(mods, MOD_ALT):
            return s.ActionOption
        # Qt on macOS reports Cmd as ControlModifier and Ctrl as MetaModifier
        cmd, ctrl = (MOD_CTRL, MOD_META) if IS_MAC else (MOD_META, MOD_CTRL)
        if _has(mods, cmd):
            return s.ActionCmd
        if _has(mods, ctrl):
            return s.ActionControl
        return s.ActionNone

    # ---- Qt entry point --------------------------------------------------

    def eventFilter(self, obj, event):
        try:
            et = event.type()
            if et not in EV_TYPES:
                return False
            if not self.settings.Enabled:
                return False
            viewer = self._viewer_for(obj)
            if viewer is None:
                return False
            self._release_qt_gestures(viewer)
            if et == EV_WHEEL:
                handled = self._on_wheel(viewer, obj, event)
            elif et == EV_NATIVE:
                handled = self._on_native(viewer, obj, event)
            elif et == EV_GESTURE:
                handled = self._on_qgesture(viewer, event)
            else:
                return False  # Show / Enter: only used to release gestures
            if handled and et != EV_GESTURE:
                # Accept, or Qt offers the same event to the parent widget
                # (the viewer itself) and it would be applied twice.
                event.accept()
            return handled
        except Exception:
            self._errors += 1
            if self._errors <= 3:
                App.Console.PrintError(
                    "TrackpadNav: error handling event\n%s\n"
                    % traceback.format_exc())
            return False

    # ---- wheel / two-finger scroll --------------------------------------

    def _on_wheel(self, viewer, widget, event):
        s = self.settings
        phase = event.phase() if hasattr(event, "phase") else None
        pd = event.pixelDelta()
        if phase is not None and PH_NONE is not None:
            # macOS trackpads (and Magic Mouse) always report a scroll
            # phase; clicky mouse wheels never do.
            from_trackpad = phase != PH_NONE
        else:
            from_trackpad = not pd.isNull()

        if not from_trackpad and s.MouseWheelToFreeCAD:
            return False  # a real mouse wheel: keep FreeCAD's zoom

        now = time.time()
        new_gesture = (phase == PH_BEGIN) or (now - self._last_t > GESTURE_GAP_S)
        momentum = phase is not None and phase == PH_MOMENTUM

        if momentum:
            self._last_t = now
            if not s.Momentum or self._coast_stopped:
                return True  # swallow the inertia tail
            mode = self._scroll_mode(event.modifiers())
            if self._last_mode is not None and mode != self._last_mode:
                # keys changed while coasting: end it, so the rest of a pan
                # never turns into an orbit (same as SolidCraft)
                self._coast_stopped = True
                return True
        else:
            self._coast_stopped = False
            mode = self._scroll_mode(event.modifiers())

        if mode == "freecad":
            return False

        if not pd.isNull():
            dx, dy = float(pd.x()), float(pd.y())
        else:
            ad = event.angleDelta()
            dx = ad.x() / 120.0 * WHEEL_NOTCH_PX
            dy = ad.y() / 120.0 * WHEEL_NOTCH_PX
            # macOS turns Shift+wheel into a horizontal scroll for mice
            if _has(event.modifiers(), MOD_SHIFT) and dy == 0.0:
                dx, dy = 0.0, dx

        # Qt convention: (dx, dy) is how the content should move on screen
        # (y down). macOS has already applied the "natural scrolling" choice.
        if mode != self._last_mode:
            new_gesture = True
        self._last_mode = mode
        self._last_t = now

        if dx == 0.0 and dy == 0.0:
            return True

        view = self._fc_view_for(viewer, new_gesture)
        if view is None:
            return False
        cam_node = _camera_node(view)
        cam = _read_camera(cam_node)
        w, h = widget.width(), widget.height()

        if mode == "pan":
            sx = -1.0 if s.InvertPanX else 1.0
            sy = -1.0 if s.InvertPanY else 1.0
            out = M.pan(cam, dx * sx * s.PanSpeed, dy * sy * s.PanSpeed, w, h)
        elif mode == "orbit":
            if new_gesture or self._pivot is None:
                self._pivot = self._pick_pivot(view, cam)
            sx = -1.0 if s.InvertOrbitX else 1.0
            sy = -1.0 if s.InvertOrbitY else 1.0
            out = M.orbit(cam, dx * sx, dy * sy,
                          ORBIT_DEG_PER_PX * s.OrbitSpeed,
                          pivot=self._pivot, style=s.OrbitStyle)
        elif mode == "zoom":
            # content moving up (fingers pushed away with natural
            # scrolling) zooms in
            amount = dy if abs(dy) >= abs(dx) else -dx
            if s.InvertZoom:
                amount = -amount
            factor = math.exp(amount * ZOOM_PER_PX * s.ZoomSpeed)
            cursor = _event_pos(event) if s.ZoomAtCursor else None
            out = M.zoom(cam, factor, cursor, w, h)
        elif mode == "roll":
            amount = dx if abs(dx) >= abs(dy) else -dy
            if s.InvertRoll:
                amount = -amount
            out = M.roll(cam, amount * ROLL_DEG_PER_PX)
        else:
            return False

        _write_camera(cam_node, out)
        return True

    def _pick_pivot(self, view, cam):
        s = self.settings
        if s.OrbitAroundSelection:
            p = _selection_center()
            if p is not None:
                self._log("orbit pivot: selection center %s" % (p,))
                return p
        if s.OrbitPivot == "origin":
            return (0.0, 0.0, 0.0)
        if s.OrbitPivot == "cursor":
            try:
                info = view.getObjectInfo(view.getCursorPos())
                if info:
                    self._log("orbit pivot under cursor: %s" % info.get("Object"))
                    return (info["x"], info["y"], info["z"])
            except Exception:
                pass
        return cam.focal_point()

    # ---- native gestures (pinch, rotate, smart zoom) ---------------------

    def _release_qt_gestures(self, viewer):
        """Stop Qt turning trackpad gestures into QGestureEvents for FreeCAD.

        FreeCAD 1.1 grabs Qt's Pinch/Pan gestures on every 3D view. On macOS
        Qt's gesture recognizer then swallows the raw pinch, twist and
        double-tap events before any event filter sees them. Releasing the
        grab lets them reach us as plain native-gesture events.
        """
        key = _cpp_ptr(viewer)
        if key in self._ungrabbed:
            return
        self._ungrabbed.add(key)
        for w in (viewer, getattr(viewer, "viewport", lambda: None)()):
            if w is None:
                continue
            for gt in (GT_PINCH, GT_PAN):
                if gt is None:
                    continue
                try:
                    w.ungrabGesture(gt)
                except Exception:
                    pass
        self._log("released Qt gestures on a 3D view")

    def _viewport_of(self, viewer):
        try:
            return viewer.viewport()
        except Exception:
            return viewer

    def _apply_pinch(self, viewer, widget, value, cursor):
        s = self.settings
        if not s.PinchZoom:
            return False
        value = max(-0.9, value * s.PinchSpeed)
        factor = 1.0 / (1.0 + value)
        if s.InvertZoom:
            factor = 1.0 / factor
        view = self._fc_view_for(viewer, False)
        if view is None:
            return False
        cam_node = _camera_node(view)
        out = M.zoom(_read_camera(cam_node), factor,
                     cursor if s.ZoomAtCursor else None,
                     widget.width(), widget.height())
        _write_camera(cam_node, out)
        return True

    def _apply_twist(self, viewer, cw_degrees):
        s = self.settings
        if s.TwistAction not in ("spin", "roll"):
            return True  # swallow so FreeCAD does nothing odd
        # Qt reports clockwise as positive; make counter-clockwise positive
        ccw = -float(cw_degrees)
        if s.InvertRoll:
            ccw = -ccw
        view = self._fc_view_for(viewer, False)
        if view is None:
            return False
        cam_node = _camera_node(view)
        cam = _read_camera(cam_node)
        if s.TwistAction == "roll":
            out = M.roll(cam, ccw)
        else:
            if self._twist_pivot is None:
                self._twist_pivot = self._pick_pivot(view, cam)
            out = M.spin(cam, ccw, self._twist_pivot)
        _write_camera(cam_node, out)
        return True

    def _apply_fit(self, viewer):
        if not self.settings.SmartZoomFitAll:
            return False
        view = self._fc_view_for(viewer, True)
        if view is None:
            return False
        view.fitAll()
        return True

    def _on_native(self, viewer, widget, event):
        gt = event.gestureType()
        if gt == NG_BEGIN or gt == NG_END:
            self._twist_pivot = None
            return False
        if gt == NG_ZOOM:
            return self._apply_pinch(viewer, widget, float(event.value()),
                                     _event_pos(event))
        if gt == NG_ROTATE:
            return self._apply_twist(viewer, float(event.value()))
        if gt == NG_SMART:
            return self._apply_fit(viewer)
        return False

    def _on_qgesture(self, viewer, event):
        """Fallback for a pinch Qt already turned into a QPinchGesture."""
        if GT_PINCH is None:
            return False
        g = event.gesture(GT_PINCH)
        if g is None:
            return False
        flags = g.changeFlags()
        widget = self._viewport_of(viewer)
        handled = False
        if _has(flags, PINCH_SCALE_CHANGED):
            sf = float(g.scaleFactor())
            if abs(sf - 1.7) < 1e-4:      # Qt's stand-in for a double tap
                handled = self._apply_fit(viewer)
            elif sf > 0.0:
                hp = widget.mapFromGlobal(g.hotSpot().toPoint())
                handled = self._apply_pinch(viewer, widget, sf - 1.0,
                                            (hp.x(), hp.y()))
        if _has(flags, PINCH_ROT_CHANGED):
            step = float(g.rotationAngle()) - float(g.lastRotationAngle())
            handled = self._apply_twist(viewer, step) or handled
        if handled:
            event.accept(g)
        return handled


# --------------------------------------------------------------------------
# public API
# --------------------------------------------------------------------------

_filter = None


def install():
    """Install the global event filter (idempotent)."""
    global _filter
    app = QtWidgets.QApplication.instance()
    if app is None:
        return False
    if _filter is None:
        _filter = TrackpadNavFilter(app)
        app.installEventFilter(_filter)
        App.Console.PrintLog("TrackpadNav: installed\n")
    return True


def uninstall():
    global _filter
    app = QtWidgets.QApplication.instance()
    if _filter is not None and app is not None:
        app.removeEventFilter(_filter)
    _filter = None


def reload_settings():
    if _filter is not None:
        _filter.settings.reload()


def set_enabled(on=True):
    Settings.save({"Enabled": bool(on)})
    reload_settings()


def toggle():
    s = Settings()
    set_enabled(not s.Enabled)
    App.Console.PrintMessage(
        "TrackpadNav %s\n" % ("enabled" if not s.Enabled else "disabled"))
