# The window that opens with the Mac installer: BEAT, an arrow, and the Applications
# folder to drag it into. Settings for dmgbuild, used by packaging/build.py.

format = "UDZO"
files = [defines["app"]]   # noqa: F821 (dmgbuild provides it)
symlinks = {"Applications": "/Applications"}
background = "builtin-arrow"
window_rect = ((200, 200), (640, 280))
default_view = "icon-view"
icon_size = 128
icon_locations = {"BEAT.app": (140, 120), "Applications": (500, 120)}
