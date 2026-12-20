# SPDX-License-Identifier: LGPL-2.1-or-later
# TrackpadNav: runs once when the FreeCAD GUI starts.
# (InitGui.py is exec'd by FreeCAD, so __file__ is not available here.)


def _trackpadnav_startup():
    import FreeCAD
    import FreeCADGui

    try:
        import TrackpadNavCore
        TrackpadNavCore.install()
    except Exception:  # never break FreeCAD startup
        import traceback
        FreeCAD.Console.PrintError(
            "TrackpadNav failed to start:\n%s\n" % traceback.format_exc())
        return

    try:
        import TrackpadNavPrefs
        # Shown as a "Trackpad Navigation" tab in Preferences > Display,
        # next to FreeCAD's own Navigation tab.
        FreeCADGui.addPreferencePage(
            TrackpadNavPrefs.TrackpadNavPreferencePage, "Display")
    except Exception:
        import traceback
        FreeCAD.Console.PrintError(
            "TrackpadNav: could not add its preferences page:\n%s\n"
            % traceback.format_exc())
        return

    FreeCAD.Console.PrintMessage(
        "TrackpadNav loaded: settings are in Preferences > Display > "
        "Trackpad Navigation\n")


_trackpadnav_startup()
