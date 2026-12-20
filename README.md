# TrackpadNav for FreeCAD

Fusion 360 / SolidCraft style trackpad navigation for FreeCAD on macOS. Two
fingers always drive the 3D view, and your left hand picks what they do with a
modifier key.

**Website and live demo:** https://madeitlv.github.io/freecad-trackpad-gestures/

| Gesture | Default action |
|---|---|
| Two-finger scroll | Pan |
| Shift + two-finger scroll | Orbit |
| Option (⌥) + two-finger scroll | Zoom |
| Cmd (⌘) + two-finger scroll | Zoom |
| Control (⌃) + two-finger scroll | Left to FreeCAD |
| Pinch | Zoom toward the pointer |
| Two-finger double tap | Fit all |
| Two-finger twist | Turn the model around Z, like SolidCraft (or roll the view) |

Clicks are untouched, so selecting, box selection and your current FreeCAD
navigation style keep working. Real mouse wheels are left to FreeCAD too.

## Install

Any of these works. The folder name inside `Mod` doesn't matter.

**From FreeCAD's Addon Manager (no copying, and it can update itself):**

1. Open **Preferences → Addon Manager** and find **Custom repositories**.
2. Add `https://github.com/MadeITLV/freecad-trackpad-gestures` with branch `main`.
3. Open **Tools → Addon Manager**, find `freecad-trackpad-gestures`, click
   **Install**, and restart FreeCAD.

**With git:**

```sh
cd ~/Library/Application\ Support/FreeCAD/v1-1/Mod   # FreeCAD 1.1; use your version's Mod folder
git clone https://github.com/MadeITLV/freecad-trackpad-gestures.git
```

Update later with `git pull` in that folder.

**By hand:** download the ZIP from GitHub (**Code → Download ZIP**) and unzip
it into the `Mod` folder.

To find your `Mod` folder, run `App.getUserAppDataDir()` in FreeCAD's Python
console (**View → Panels → Python console**). `Mod` is inside the folder it
prints, for example `~/Library/Application Support/FreeCAD/v1-1/Mod` for 1.1.

After restarting, the Report view (**View → Panels → Report view**) should say
`TrackpadNav loaded`. If it shows an error instead, please open an issue with it.

> There is deliberately no `package.xml`: FreeCAD 1.1 skips the startup script
> of any addon whose `package.xml` doesn't declare a workbench.

To try it without installing, paste this into the Python console (change the
path to where the files are):

```python
import sys; sys.path.append("/path/to/freecad-trackpad-gestures")
import TrackpadNavCore; TrackpadNavCore.install()
```

## Settings

**Preferences → Display → Trackpad Navigation** (a tab next to FreeCAD's own Navigation tab) lets you:

- pick a preset: **Fusion 360 / SolidCraft** (scroll pans, Shift + scroll
  orbits) or **Blender** (scroll orbits, Shift + scroll pans)
- or choose what plain scroll and each modifier does yourself (Pan, Orbit,
  Zoom, Roll, or leave it to FreeCAD)
- pick turntable orbit (Z stays up) or free trackball orbit
- orbit around the view center, the world origin, the point under the
  pointer, or the selection
- choose what a two-finger twist does: turn the model around Z, roll the view,
  or nothing
- turn pinch zoom, zoom-to-pointer, double-tap fit and inertia on or off
- change speeds and reverse any direction

Quick on/off from the Python console: `import TrackpadNavCore; TrackpadNavCore.toggle()`

## Notes

- Directions follow your macOS "natural scrolling" setting: with it on, the
  model follows your fingers.
- Inertia (movement continuing after you lift your fingers) is on, as in
  SolidCraft. It stops as soon as you press or release a modifier key, so a
  pan never turns into an orbit. You can turn it off in Preferences.
- If something misbehaves, turn on `Debug` in
  **Tools → Edit parameters → BaseApp/Preferences/Mod/TrackpadNav** and check
  the Report view.
- Written for FreeCAD 0.21, 1.0 and 1.1 (Qt5 and Qt6 builds).
- FreeCAD 1.1 grabs Qt's pinch gesture on every 3D view, which hides the raw
  trackpad pinch, twist and double tap. TrackpadNav releases that grab on the
  views it handles.

## Development

`tests/` runs without FreeCAD: `pip install PySide6 numpy`, then
`python3 tests/test_math.py` and `python3 tests/test_qt.py`.

## License

LGPL-2.1-or-later, the same as FreeCAD.
