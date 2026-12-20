import os, sys, math, random
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import numpy as np
import TrackpadNavMath as M

def close(a, b, tol=1e-6):
    return all(abs(x - y) < tol for x, y in zip(a, b))

# qrot vs rotation matrix (Rodrigues)
for _ in range(200):
    ax = np.random.randn(3); ang = random.uniform(-3, 3); v = np.random.randn(3)
    k = ax / np.linalg.norm(ax)
    K = np.array([[0,-k[2],k[1]],[k[2],0,-k[0]],[-k[1],k[0],0]])
    R = np.eye(3) + math.sin(ang)*K + (1-math.cos(ang))*K@K
    assert close(M.qrot(M.qaxis(ax, ang), v), R@v)
    # qmul order: (a*b) applies b then a
    ax2 = np.random.randn(3); ang2 = random.uniform(-3,3)
    a, b = M.qaxis(ax, ang), M.qaxis(ax2, ang2)
    assert close(M.qrot(M.qmul(a, b), v), M.qrot(a, M.qrot(b, v)))
print("quaternion ok")

# FreeCAD front view: camera looks along +Y, Z up
front = M.qaxis((1,0,0), math.pi/2)
for ortho, size in ((True, 100.0), (False, math.radians(45))):
    cam = M.CameraState((0, -200, 0), front, 200, size, ortho)
    assert close(cam.direction(), (0,1,0)) and close(cam.up(), (0,0,1)) and close(cam.right(), (1,0,0))
    W, H = 800, 600
    P = (10.0, 0.0, 5.0)   # point on focal plane
    p0 = M.project(cam, P, W, H)
    # pan: point follows the drag
    c2 = M.pan(cam, 30, -20, W, H)
    p1 = M.project(c2, P, W, H)
    assert close(p1, (p0[0]+30, p0[1]-20), 1e-6), (p0, p1)
    # zoom at cursor keeps the point under the cursor fixed
    cur = (600.0, 150.0)
    for f in (0.5, 0.9, 1.7):
        c3 = M.zoom(cam, f, cur, W, H)
        # world point currently under cursor on focal plane
        vw, vh = cam.visible_size(W/H)
        nx, ny = cur[0]/W-0.5, 0.5-cur[1]/H
        Q = M.vadd(cam.focal_point(), M.vadd(M.vmul(cam.right(), nx*vw), M.vmul(cam.up(), ny*vh)))
        assert close(M.project(cam, Q, W, H), cur, 1e-6)
        assert close(M.project(c3, Q, W, H), cur, 1e-6), (ortho, f, M.project(c3, Q, W, H))
        # zoom in -> things get bigger: distance between two points grows
        A, B = (0,0,0), (10,0,0)
        dA = M.project(cam, A, W, H)[0]-M.project(cam, B, W, H)[0]
        dB = M.project(c3, A, W, H)[0]-M.project(c3, B, W, H)[0]
        assert (abs(dB) > abs(dA)) == (f < 1)
    # orbit: drag right -> a point in front of the pivot moves right on screen
    piv = cam.focal_point()
    front_pt = M.vadd(piv, (0, -20, 0))  # closer to camera than pivot
    left_pt = M.vadd(piv, (20, 0, 0))
    c4 = M.orbit(cam, 40, 0, 0.35, piv, "turntable")
    assert M.project(c4, front_pt, W, H)[0] > M.project(cam, front_pt, W, H)[0] + 1
    assert close(c4.up(), (0,0,1)) or c4.up()[2] > 0.99  # turntable keeps Z up (no pitch)
    # orbit: drag down -> point in front moves down on screen (top tilts toward viewer)
    c5 = M.orbit(cam, 0, 40, 0.35, piv, "turntable")
    assert M.project(c5, front_pt, W, H)[1] > M.project(cam, front_pt, W, H)[1] + 1
    # pivot stays put on screen
    assert close(M.project(c5, piv, W, H), M.project(cam, piv, W, H), 1e-6)
    # turntable: big combined orbit keeps camera right vector horizontal
    c6 = M.orbit(M.orbit(cam, 300, 100, 0.35, piv), -50, 200, 0.35, piv)
    assert abs(c6.right()[2]) < 1e-9
    # roll: positive turns scene CCW -> point to the right of centre moves up
    c7 = M.roll(cam, 10)
    pr = M.vadd(cam.focal_point(), (30, 0, 0))
    assert M.project(c7, pr, W, H)[1] < M.project(cam, pr, W, H)[1] - 1
    # portrait window: pan still exact
    c8 = M.pan(cam, 12, 7, 300, 900)
    assert close(M.project(c8, P, 300, 900), tuple(a+b for a, b in zip(M.project(cam, P, 300, 900), (12, 7))), 1e-6)
print("camera ops ok")
# spin: CCW (from above) twist -> a point in front of the pivot moves right on screen in front view
cam = M.CameraState((0, -200, 0), front, 200, 100.0, True)
piv = cam.focal_point(); fp = M.vadd(piv, (0, -20, 0))
c = M.spin(cam, 10, piv)
# model CCW from above: point at -Y (front) moves toward +X
assert M.project(c, fp, 800, 600)[0] > M.project(cam, fp, 800, 600)[0] + 1
assert abs(c.right()[2]) < 1e-9 and close(M.project(c, piv, 800, 600), M.project(cam, piv, 800, 600))
print("spin ok")
