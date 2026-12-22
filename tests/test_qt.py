import os, sys, types, math
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import os; os.environ["QT_QPA_PLATFORM"] = "offscreen"
import PySide6
from PySide6 import QtCore, QtGui, QtWidgets
shim = types.ModuleType("PySide"); shim.QtCore, shim.QtGui, shim.QtWidgets = QtCore, QtGui, QtWidgets
sys.modules["PySide"] = shim; sys.modules["PySide.QtCore"]=QtCore; sys.modules["PySide.QtGui"]=QtGui; sys.modules["PySide.QtWidgets"]=QtWidgets

# ---- fake FreeCAD params
store = {}
class Grp:
    def GetBool(s,k,d): return store.get(k,d)
    GetFloat = GetString = GetBool
    def SetBool(s,k,v): store[k]=v
    SetFloat = SetString = SetBool
class Console:
    def PrintMessage(s,m): print("MSG", m, end="")
    def PrintError(s,m): print("ERR", m, end="")
    PrintLog = PrintWarning = PrintMessage
App = types.ModuleType("FreeCAD"); App.ParamGet=lambda p: Grp(); App.Console=Console(); App.listDocuments=lambda: {"D":None}
sys.modules["FreeCAD"]=App

# ---- fake pivy/coin camera
class F:
    def __init__(s,v): s.v=v
    def getValue(s): return s.v
    def setValue(s,v): s.v=v
class Rot:
    def __init__(s,*q): s.q=q
    def getValue(s): return s.q
class TypeId:
    def __init__(s,o): s.o=o
    def isDerivedFrom(s,o): return s.o==o
coin = types.ModuleType("coin")
coin.SbVec3f=lambda *a: a; coin.SbRotation=Rot
coin.SoOrthographicCamera=types.SimpleNamespace(getClassTypeId=lambda: "ortho")
pivy_loaded=[False]
def _pivy_getattr(name):
    if name != "coin": raise AttributeError(name)
    pivy_loaded[0]=True; return coin
pivy=types.ModuleType("pivy"); pivy.__getattr__=_pivy_getattr; sys.modules["pivy"]=pivy; sys.modules["pivy.coin"]=coin
import TrackpadNavMath as M
front = M.qaxis((1,0,0), math.pi/2)
class Cam:
    def __init__(s):
        s.position=F((0,-200,0)); s.orientation=F(Rot(*front)); s.focalDistance=F(200.0); s.height=F(100.0); s.heightAngle=F(0.7)
    def getTypeId(s): return TypeId("ortho")
    def enableNotify(s,b): pass
    def touch(s): pass
cam = Cam()

app = QtWidgets.QApplication([])
ungrabs=[]
class Viewer(QtWidgets.QGraphicsView):
    def ungrabGesture(self, t):
        ungrabs.append(t); return super().ungrabGesture(t)
viewer = Viewer(); viewer.resize(800,600); viewer.show(); app.processEvents()
vp = viewer.viewport()
got = []
class Spy(QtCore.QObject):
    def eventFilter(s,o,e):
        if e.type() in (QtCore.QEvent.Type.Wheel, QtCore.QEvent.Type.NativeGesture): got.append(e.type())
        return False
spy=Spy(); vp.installEventFilter(spy)

class FCView:
    def graphicsView(s): return viewer
    def getCameraNode(s):
        # like FreeCAD: fails until something has imported pivy.coin
        if not pivy_loaded[0]: raise RuntimeError("No SWIG wrapped library loaded")
        return cam
    def getCursorPos(s): return (1,1)
    def getObjectInfo(s,p): return {"x":1.0,"y":2.0,"z":3.0,"Object":"Box"}
    fits=0
    def fitAll(s): FCView.fits+=1
gdoc = types.SimpleNamespace(mdiViewsOfType=lambda t: [FCView()])
Gui=types.ModuleType("FreeCADGui"); Gui.getDocument=lambda n: gdoc; Gui.ActiveDocument=None; Gui.addPreferencePage=lambda *a: None
sys.modules["FreeCADGui"]=Gui

import TrackpadNavCore as C
Qt = QtCore.Qt
C.IS_MAC = True
C.TrackpadNavFilter._viewer_for = staticmethod(lambda o: viewer if (o is vp or o is viewer) else None)
viewer.grabGesture(Qt.GestureType.PinchGesture) if False else None
writes=[0]; _w=C._write_camera
def _cw(*a): writes[0]+=1; return _w(*a)
C._write_camera=_cw
assert C.install()
def wheel(dx, dy, mods=Qt.KeyboardModifier.NoModifier, phase=Qt.ScrollPhase.ScrollUpdate, pixel=True):
    pos = QtCore.QPointF(400,300)
    e = QtGui.QWheelEvent(pos, vp.mapToGlobal(pos), QtCore.QPoint(dx,dy) if pixel else QtCore.QPoint(),
                          QtCore.QPoint(dx*3,dy*3) if pixel else QtCore.QPoint(dx, dy), Qt.MouseButton.NoButton, mods, phase, False)
    got.clear(); app.sendEvent(vp, e); return bool(got)  # True = reached widget (not consumed)
def state(): return (cam.position.v, cam.orientation.v.q, cam.height.v)

s0 = state()
assert wheel(0,0,phase=Qt.ScrollPhase.ScrollBegin) is False
assert wheel(30, 0) is False
p = cam.position.v; assert p[0] < -1e-6 and abs(p[2])<1e-9, p   # pan: camera moved left => content right
print("pan ok", p)
s1 = state()
assert wheel(40, 0, Qt.KeyboardModifier.ShiftModifier) is False
assert cam.orientation.v.q != s1[1]; print("shift orbit ok")
h = cam.height.v
assert wheel(0, -50, Qt.KeyboardModifier.AltModifier) is False
assert cam.height.v < h; print("option zoom in ok", h, cam.height.v)
h = cam.height.v
assert wheel(0, 50, Qt.KeyboardModifier.ControlModifier) is False  # Cmd on mac
assert cam.height.v > h; print("cmd zoom out ok")
st = state()
assert wheel(0, 50, Qt.KeyboardModifier.MetaModifier) is True and state()==st; print("control -> freecad passthrough ok")
st = state()
assert wheel(0, 120, phase=Qt.ScrollPhase.NoScrollPhase, pixel=False) is True and state()==st; print("mouse wheel passthrough ok")
assert wheel(10, 10, phase=Qt.ScrollPhase.ScrollMomentum) is False and state()==st; print("momentum after mode change swallowed ok")
# momentum continues pan when keys unchanged, stops when they change
import time; time.sleep(0.4)
wheel(0,0,phase=Qt.ScrollPhase.ScrollBegin); wheel(10,0)
st=state(); assert wheel(10,0,phase=Qt.ScrollPhase.ScrollMomentum) is False and state()!=st; print("coast continues ok")
st=state(); wheel(10,0,Qt.KeyboardModifier.ShiftModifier,phase=Qt.ScrollPhase.ScrollMomentum); assert state()==st
wheel(10,0,phase=Qt.ScrollPhase.ScrollMomentum); assert state()==st; print("coast stops on key change ok")
def native(t, v):
    e = QtGui.QNativeGestureEvent(t, QtGui.QPointingDevice.primaryPointingDevice(), 2, QtCore.QPointF(100,100), QtCore.QPointF(100,100), vp.mapToGlobal(QtCore.QPointF(100,100)), v, QtCore.QPointF(), 0)
    got.clear(); app.sendEvent(vp, e); return bool(got)
# twist spin keeps Z up
native(Qt.NativeGestureType.BeginNativeGesture, 0)
st=state(); assert native(Qt.NativeGestureType.RotateNativeGesture, -15.0) is False and state()!=st
up = M.qrot(cam.orientation.v.q, (1,0,0)); assert abs(up[2])<1e-9; print("twist spin ok")
store["TwistAction"]="roll"; C.reload_settings()
st=state(); native(Qt.NativeGestureType.RotateNativeGesture, -15.0); r = M.qrot(cam.orientation.v.q, (1,0,0)); assert abs(r[2])>0.1; print("twist roll ok")
store["TwistAction"]="spin"; C.reload_settings()
# pinch
h = cam.height.v
e = QtGui.QNativeGestureEvent(Qt.NativeGestureType.ZoomNativeGesture, QtGui.QPointingDevice.primaryPointingDevice(), 2, QtCore.QPointF(100,100), QtCore.QPointF(100,100), vp.mapToGlobal(QtCore.QPointF(100,100)), 0.1, QtCore.QPointF(), 0)
writes[0]=0
got.clear(); app.sendEvent(vp, e); assert not got and cam.height.v < h and writes[0]==1, writes; print("pinch zoom ok (applied once)", h, cam.height.v)
assert Qt.GestureType.PinchGesture in ungrabs and Qt.GestureType.PanGesture in ungrabs; print("released Qt gesture grab ok")
# QGestureEvent fallback
g = QtWidgets.QPinchGesture(); g.setScaleFactor(1.2); g.setChangeFlags(QtWidgets.QPinchGesture.ChangeFlag.ScaleFactorChanged); g.setHotSpot(QtCore.QPointF(vp.mapToGlobal(QtCore.QPoint(50,50))))
viewer.grabGesture(Qt.GestureType.PinchGesture); C._filter._ungrabbed.clear()
ge = QtWidgets.QGestureEvent([g]); h=cam.height.v
app.sendEvent(viewer, ge); assert cam.height.v < h; print("QGesture pinch fallback ok", h, cam.height.v)
g2 = QtWidgets.QPinchGesture(); g2.setLastRotationAngle(0); g2.setRotationAngle(-20); g2.setChangeFlags(QtWidgets.QPinchGesture.ChangeFlag.RotationAngleChanged)
viewer.grabGesture(Qt.GestureType.PinchGesture); C._filter._ungrabbed.clear()
st=state(); app.sendEvent(viewer, QtWidgets.QGestureEvent([g2])); assert state()!=st; print("QGesture twist fallback ok")
e = QtGui.QNativeGestureEvent(Qt.NativeGestureType.SmartZoomNativeGesture, QtGui.QPointingDevice.primaryPointingDevice(), 2, QtCore.QPointF(100,100), QtCore.QPointF(100,100), vp.mapToGlobal(QtCore.QPointF(100,100)), 0, QtCore.QPointF(), 0)
got.clear(); app.sendEvent(vp, e); assert FCView.fits==1; print("smart zoom fit ok")
# cursor pivot
store["OrbitPivot"]="cursor"; C.reload_settings()
import time; time.sleep(0.4)
wheel(5,0,Qt.KeyboardModifier.ShiftModifier, Qt.ScrollPhase.ScrollBegin)
assert C._filter._pivot == (1.0,2.0,3.0); print("cursor pivot ok")
store["OrbitPivot"]="origin"; C.reload_settings(); time.sleep(0.4)
wheel(5,0,Qt.KeyboardModifier.ShiftModifier, Qt.ScrollPhase.ScrollBegin)
assert C._filter._pivot == (0.0,0.0,0.0); print("origin pivot ok")
# disabled
C.set_enabled(False); st=state()
assert wheel(30,0) is True and state()==st; print("disable ok")
# prefs page builds and round-trips
C.set_enabled(True)
import TrackpadNavPrefs as P
pg = P.TrackpadNavPreferencePage(); pg.loadSettings()
pg.combos["ActionNone"].setCurrentIndex(pg.combos["ActionNone"].findData("orbit"))
pg.speeds["PanSpeed"].setValue(2.5); pg.saveSettings()
assert store["ActionNone"]=="orbit" and store["PanSpeed"]==2.5 and C._filter.settings.ActionNone=="orbit"
assert pg.preset.currentData()=="custom"
pg.preset.setCurrentIndex(pg.preset.findData("blender")); assert pg.combos["ActionNone"].currentData()=="orbit" and pg.combos["ActionShift"].currentData()=="pan"
pg._restore_defaults(); assert pg.combos["ActionNone"].currentData()=="pan" and pg.preset.currentData()=="fusion" and pg.twist.currentData()=="spin"
print("prefs ok")
print("ALL OK")
