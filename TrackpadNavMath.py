# SPDX-License-Identifier: LGPL-2.1-or-later
"""Pure-Python camera math for TrackpadNav.

Nothing here imports FreeCAD, Coin or Qt, so it can be unit tested anywhere.

Conventions
-----------
* Quaternions are tuples ``(x, y, z, w)``, the same order Coin's
  ``SbRotation.getValue()`` returns.
* ``qrot(q, v)`` rotates vector ``v`` by ``q`` (Hamilton product q v q*).
* A camera orientation maps camera-local vectors to world vectors. The camera
  looks along local -Z, local +Y is screen-up and local +X is screen-right.
* Screen deltas are in Qt widget pixels: +x is right, +y is DOWN.
"""

import math

EPS = 1e-12


# --------------------------------------------------------------------------
# vectors
# --------------------------------------------------------------------------

def vadd(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def vsub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def vmul(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def vdot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def vlen(a):
    return math.sqrt(vdot(a, a))


def vnorm(a):
    n = vlen(a)
    if n < EPS:
        return (0.0, 0.0, 0.0)
    return (a[0] / n, a[1] / n, a[2] / n)


# --------------------------------------------------------------------------
# quaternions
# --------------------------------------------------------------------------

def qaxis(axis, angle_rad):
    """Quaternion for a right-handed rotation of ``angle_rad`` about ``axis``."""
    ax = vnorm(axis)
    s = math.sin(angle_rad / 2.0)
    return (ax[0] * s, ax[1] * s, ax[2] * s, math.cos(angle_rad / 2.0))


def qmul(a, b):
    """Hamilton product a*b: applying the result rotates by b first, then a."""
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    )


def qnorm(q):
    n = math.sqrt(sum(c * c for c in q))
    if n < EPS:
        return (0.0, 0.0, 0.0, 1.0)
    return tuple(c / n for c in q)


def qrot(q, v):
    """Rotate vector v by unit quaternion q."""
    x, y, z, w = q
    # t = 2 * cross(q.xyz, v)
    tx = 2.0 * (y * v[2] - z * v[1])
    ty = 2.0 * (z * v[0] - x * v[2])
    tz = 2.0 * (x * v[1] - y * v[0])
    # v' = v + w*t + cross(q.xyz, t)
    return (
        v[0] + w * tx + (y * tz - z * ty),
        v[1] + w * ty + (z * tx - x * tz),
        v[2] + w * tz + (x * ty - y * tx),
    )


# --------------------------------------------------------------------------
# camera state
# --------------------------------------------------------------------------

class CameraState(object):
    """A plain snapshot of the camera fields that navigation touches.

    ``size`` is ``height`` for an orthographic camera and ``heightAngle``
    (radians) for a perspective one.
    """

    def __init__(self, position, orientation, focal_distance, size,
                 orthographic=True):
        self.position = tuple(position)
        self.orientation = qnorm(tuple(orientation))
        self.focal_distance = float(focal_distance)
        self.size = float(size)
        self.orthographic = bool(orthographic)

    def copy(self):
        return CameraState(self.position, self.orientation,
                           self.focal_distance, self.size, self.orthographic)

    # camera axes in world space
    def direction(self):
        return qrot(self.orientation, (0.0, 0.0, -1.0))

    def up(self):
        return qrot(self.orientation, (0.0, 1.0, 0.0))

    def right(self):
        return qrot(self.orientation, (1.0, 0.0, 0.0))

    def focal_point(self):
        return vadd(self.position, vmul(self.direction(), self.focal_distance))

    def visible_size(self, aspect):
        """World-space (width, height) visible at the focal plane.

        Mirrors Coin's default ADJUST_CAMERA viewport mapping: when the
        window is taller than wide, the camera height is stretched so the
        full height fits horizontally.
        """
        if self.orthographic:
            h = self.size
        else:
            h = 2.0 * self.focal_distance * math.tan(self.size / 2.0)
        aspect = max(aspect, 1e-6)
        if aspect < 1.0:
            h = h / aspect
        return (h * aspect, h)


# --------------------------------------------------------------------------
# navigation operations (each returns a new CameraState)
# --------------------------------------------------------------------------

def pan(cam, dx_px, dy_px, viewport_w, viewport_h):
    """Move the camera so the scene follows a screen drag of (dx, dy) px."""
    vw, vh = cam.visible_size(float(viewport_w) / max(viewport_h, 1))
    upp = vh / max(viewport_h, 1)  # world units per pixel
    move = vadd(vmul(cam.right(), -dx_px * upp), vmul(cam.up(), dy_px * upp))
    out = cam.copy()
    out.position = vadd(cam.position, move)
    return out


def rotate_about(cam, pivot, q):
    """Rotate the camera rigidly by world rotation q about point ``pivot``."""
    out = cam.copy()
    out.position = vadd(pivot, qrot(q, vsub(cam.position, pivot)))
    out.orientation = qnorm(qmul(q, cam.orientation))
    return out


def orbit(cam, dx_px, dy_px, deg_per_px, pivot=None, style="turntable",
          world_up=(0.0, 0.0, 1.0)):
    """Orbit so the scene turns the way a screen drag of (dx, dy) suggests.

    turntable: horizontal motion spins about ``world_up`` (FreeCAD is Z-up),
               vertical motion tilts about the camera's right axis.
    trackball: horizontal motion spins about the camera's up axis instead.
    """
    if pivot is None:
        pivot = cam.focal_point()
    yaw = math.radians(-dx_px * deg_per_px)
    pitch = math.radians(-dy_px * deg_per_px)

    yaw_axis = world_up if style == "turntable" else cam.up()
    out = cam
    if abs(yaw) > 0.0:
        out = rotate_about(out, pivot, qaxis(yaw_axis, yaw))
    if abs(pitch) > 0.0:
        out = rotate_about(out, pivot, qaxis(out.right(), pitch))
    if out is cam:
        out = cam.copy()
    return out


def spin(cam, angle_deg, pivot=None, world_up=(0.0, 0.0, 1.0)):
    """Turn the model about the world up axis through ``pivot``.

    Positive turns the model counter-clockwise as seen from above (so a
    counter-clockwise two-finger twist makes the model follow the fingers).
    Pitch and roll of the view are kept.
    """
    if pivot is None:
        pivot = cam.focal_point()
    # model CCW from above == camera turning clockwise about +Z
    return rotate_about(cam, pivot, qaxis(world_up, -math.radians(angle_deg)))


def roll(cam, angle_deg):
    """Spin the camera about its view axis. Positive turns the scene CCW."""
    q = qaxis(cam.direction(), math.radians(angle_deg))
    return rotate_about(cam, cam.position, q)


def zoom(cam, factor, cursor_px=None, viewport_w=1, viewport_h=1,
         min_size=1e-7, max_size=1e9):
    """Zoom by ``factor`` (< 1 zooms in) keeping the cursor point fixed.

    Orthographic: scales the camera height and shifts sideways.
    Perspective: dollies along the ray through the cursor.
    """
    factor = max(1e-3, min(1e3, float(factor)))
    out = cam.copy()
    aspect = float(viewport_w) / max(viewport_h, 1)
    vw, vh = cam.visible_size(aspect)

    if cursor_px is None:
        nx = ny = 0.0
    else:
        nx = cursor_px[0] / float(max(viewport_w, 1)) - 0.5
        ny = 0.5 - cursor_px[1] / float(max(viewport_h, 1))
    lateral = vadd(vmul(cam.right(), nx * vw), vmul(cam.up(), ny * vh))

    if cam.orthographic:
        new_size = min(max_size, max(min_size, cam.size * factor))
        factor = new_size / cam.size if cam.size > 0 else 1.0
        out.size = new_size
        out.position = vadd(cam.position, vmul(lateral, 1.0 - factor))
    else:
        target = vadd(cam.focal_point(), lateral)
        out.position = vadd(cam.position,
                            vmul(vsub(target, cam.position), 1.0 - factor))
        out.focal_distance = max(min_size, cam.focal_distance * factor)
    return out


def project(cam, point, viewport_w, viewport_h):
    """World point -> Qt widget pixel (x right, y down). For tests."""
    rel = vsub(point, cam.position)
    x = vdot(rel, cam.right())
    y = vdot(rel, cam.up())
    depth = vdot(rel, cam.direction())
    vw, vh = cam.visible_size(float(viewport_w) / viewport_h)
    if not cam.orthographic:
        scale = cam.focal_distance / depth
        x *= scale
        y *= scale
    px = (x / vw + 0.5) * viewport_w
    py = (0.5 - y / vh) * viewport_h
    return (px, py)
