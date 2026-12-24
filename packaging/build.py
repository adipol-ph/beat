"""
Builds the BEAT installer for the system it runs on.

    python -m pip install . pyinstaller
    python packaging/build.py

Linux: dist/beat-pulsar_<version>_amd64.deb, opened by the software centre of Ubuntu,
Linux Mint and Debian. It runs on the Linux release it was built on and on newer ones,
so build it on an old one.
Windows: dist/BEAT-<version>-setup.exe. Needs Inno Setup 6 (https://jrsoftware.org).

Both contain Python and everything else, so installing needs no internet connection.
"""

from importlib import metadata
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6 import QtCore, QtGui   # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from beat import __version__   # noqa: E402

WINDOWS = sys.platform == "win32"
BUILD, DIST = ROOT / "build" / "installer", ROOT / "dist"
PACKAGE = "beat-pulsar"
LIBRARIES = ("PySide6-Essentials", "shiboken6", "numpy", "pyqtgraph", "pyserial")

# Qt parts that PyInstaller adds because of Qt's plugins, but that BEAT never uses.
NOT_NEEDED = ("*Qt6Pdf*", "*Qt6Quick*", "*Qt6Qml*", "*Qt6VirtualKeyboard*", "*qpdf*",
              "*virtualkeyboard*", "opengl32sw.dll", "translations",
              "egldeviceintegrations", "generic", "libqeglfs.so", "libqlinuxfb.so", "libqvnc.so",
              "libqvkkhrdisplay.so", "libqminimalegl.so", "libQt6EglF*",
              "libqgtk3.so")   # would bring the builder's whole GTK desktop along

DESKTOP_ENTRY = """[Desktop Entry]
Type=Application
Name=BEAT
Comment=Measure the spin of a model pulsar
Comment[th]=วัดคาบการหมุนของแบบจำลองพัลซาร์
Exec=/usr/bin/beat
Icon=beat-pulsar
Terminal=false
Categories=Education;Astronomy;
"""

METAINFO = """<?xml version="1.0" encoding="UTF-8"?>
<component type="desktop-application">
  <id>io.github.adipol_ph.beat</id>
  <name>BEAT</name>
  <summary>Measure the spin of a model pulsar</summary>
  <metadata_license>CC0-1.0</metadata_license>
  <project_license>MIT</project_license>
  <developer id="io.github.adipol-ph"><name>Adipol Phosrisom</name></developer>
  <description><p>Basic Experiment for Astronomical Timing: shows the light of a spinning
  model pulsar, and finds its spin period the way radio astronomers do. A simulated pulsar
  is included, so it can be tried without any hardware.</p></description>
  <launchable type="desktop-id">beat-pulsar.desktop</launchable>
  <url type="homepage">https://github.com/adipol-ph/beat</url>
  <content_rating type="oars-1.1"/>
  <releases><release version="{version}" date="{date}"/></releases>
</component>
"""

# Whoever sits at the computer may use the ESP32's two kinds of USB chip, without being
# in the dialout group. ModemManager would otherwise send modem commands to the board.
UDEV_RULES = """SUBSYSTEM=="tty", ATTRS{idVendor}=="1a86", ATTRS{idProduct}=="7523", TAG+="uaccess", ENV{ID_MM_DEVICE_IGNORE}="1"
SUBSYSTEM=="tty", ATTRS{idVendor}=="10c4", ATTRS{idProduct}=="ea60", TAG+="uaccess", ENV{ID_MM_DEVICE_IGNORE}="1"
"""

# Used when installing and when removing: applies the USB rules to boards already plugged in.
UDEV_SCRIPT = """#!/bin/sh
set -e
if [ -d /run/udev ] && command -v udevadm >/dev/null; then
    udevadm control --reload || true
    udevadm trigger --subsystem-match=tty || true
fi
"""


def draw_icon(size: int) -> QtGui.QImage:
    from PySide6 import QtSvg
    image = QtGui.QImage(size, size, QtGui.QImage.Format.Format_ARGB32)
    image.fill(0)
    painter = QtGui.QPainter(image)
    QtSvg.QSvgRenderer(str(ROOT / "beat/desktop/icon.svg")).render(painter)
    painter.end()
    return image


def write_windows_icon(path: Path):
    """Write an .ico file, which is a list of PNG pictures in several sizes."""
    pictures = []
    for size in (16, 24, 32, 48, 64, 128, 256):
        data = QtCore.QBuffer()
        data.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
        draw_icon(size).save(data, "PNG")
        pictures.append((size % 256, bytes(data.data())))
    header, position = struct.pack("<HHH", 0, 1, len(pictures)), 6 + 16 * len(pictures)
    for size, data in pictures:
        header += struct.pack("<BBBBHHII", size, size, 0, 0, 1, 32, len(data), position)
        position += len(data)
    path.write_bytes(header + b"".join(data for _, data in pictures))


def copy_licences(folder: Path):
    """Copy the licences of everything that is included."""
    shutil.copy(ROOT / "LICENSE", folder / "BEAT-LICENSE.txt")
    shutil.copy(ROOT / "beat/desktop/fonts/OFL.txt", folder / "NotoSansThai-OFL.txt")
    for file in (ROOT / "packaging/licences").iterdir():
        shutil.copy(file, folder)
    for name in LIBRARIES:
        package = metadata.distribution(name)
        for file in package.files or ():
            if re.match(r"(licen[sc]e|copying|notice)", file.name, re.IGNORECASE):
                part = "-".join(file.parts[1:]).removeprefix("licenses-").removesuffix(".txt")
                shutil.copy(package.locate_file(file), folder / f"{name}-{part}.txt")
    (folder / "README.txt").write_text(
        "BEAT is made with these libraries:\n\n" + "".join(
            f"{name} {metadata.version(name)}\n" for name in LIBRARIES) +
        f"Python {sys.version.split()[0]} (PSF licence, https://docs.python.org/3/license.html)\n\n"
        "Qt and PySide6 are used under the LGPL version 3 (LGPL-3.txt, which adds to GPL-3.txt).\n"
        "They are separate files in the program's folder and can be replaced. Their source code is\n"
        "at https://download.qt.io/official_releases/.\n")


def build_app() -> Path:
    """Put BEAT, Python and the libraries in one folder and return it."""
    icon = BUILD / "beat.ico"
    write_windows_icon(icon)
    resources = os.pathsep.join
    subprocess.run([
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--windowed", "--name", "BEAT",
        "--icon", str(icon), "--paths", str(ROOT),
        "--distpath", str(BUILD), "--workpath", str(BUILD / "work"), "--specpath", str(BUILD),
        "--add-data", resources((str(ROOT / "beat/desktop/*.svg"), "beat/desktop")),
        "--add-data", resources((str(ROOT / "beat/desktop/fonts"), "beat/desktop/fonts")),
        "--exclude-module", "tkinter", "--exclude-module", "PySide6.QtNetwork",
        str(ROOT / "beat/desktop/__main__.py")], check=True)
    app = BUILD / "BEAT"
    for pattern in NOT_NEEDED:
        for path in list(app.rglob(pattern)):
            shutil.rmtree(path) if path.is_dir() else path.unlink(missing_ok=True)
    if not WINDOWS:
        remove_unused_libraries(app)
    (app / "licences").mkdir()
    copy_licences(app / "licences")
    return app


def linux_programs(folder: Path) -> dict:
    """Return the programs and libraries in a folder, with what objdump tells about them."""
    paths = [p for p in folder.rglob("*") if p.is_file() and not p.is_symlink()
             and p.open("rb").read(4) == b"\x7fELF"]
    return {path: subprocess.run(["objdump", "-p", "-T", str(path)], capture_output=True,
                                 text=True, check=True).stdout for path in paths}


def remove_unused_libraries(app: Path):
    """Remove the libraries that only the deleted Qt plugins needed."""
    programs = linux_programs(app)
    while True:
        needed = set(re.findall(r"NEEDED +(\S+)", "".join(programs.values())))
        unused = [path for path in programs if path.parent == app / "_internal"
                  and path.name not in needed and not path.name.startswith("libpython")]
        if not unused:
            return
        for path in unused:
            path.unlink()
            del programs[path]


def needed_glibc(app: Path) -> str:
    """Return the oldest version of the C library that all the programs run with."""
    versions = re.findall(r"GLIBC_2\.(\d+)", "".join(linux_programs(app).values()))
    return f"2.{max(map(int, versions))}"


def build_deb(app: Path) -> Path:
    tree = BUILD / "deb"
    shutil.copytree(app, tree / "opt/beat-pulsar", symlinks=True)
    files = {
        f"usr/share/applications/{PACKAGE}.desktop": DESKTOP_ENTRY,
        f"usr/share/metainfo/{PACKAGE}.metainfo.xml": METAINFO.format(
            version=__version__, date=QtCore.QDate.currentDate().toString("yyyy-MM-dd")),
        f"usr/lib/udev/rules.d/70-{PACKAGE}.rules": UDEV_RULES,
        f"usr/share/doc/{PACKAGE}/copyright": (ROOT / "LICENSE").read_text() +
            "\nThe licences of the included libraries are in /opt/beat-pulsar/licences.\n",
        f"usr/share/icons/hicolor/scalable/apps/{PACKAGE}.svg":
            (ROOT / "beat/desktop/icon.svg").read_text(),
        "DEBIAN/postinst": UDEV_SCRIPT,
        "DEBIAN/postrm": UDEV_SCRIPT,
    }
    for name, text in files.items():
        (tree / name).parent.mkdir(parents=True, exist_ok=True)
        (tree / name).write_text(text)
    for size in (48, 128, 256):
        folder = tree / f"usr/share/icons/hicolor/{size}x{size}/apps"
        folder.mkdir(parents=True)
        draw_icon(size).save(str(folder / f"{PACKAGE}.png"))
    (tree / "usr/bin").mkdir()
    (tree / "usr/bin/beat").symlink_to("/opt/beat-pulsar/BEAT")
    size_kb = sum(f.lstat().st_size for f in tree.rglob("*") if f.is_file()) // 1024
    (tree / "DEBIAN/control").write_text(f"""Package: {PACKAGE}
Version: {__version__}
Architecture: amd64
Maintainer: Adipol Phosrisom <adipol-ph@users.noreply.github.com>
Installed-Size: {size_kb}
Depends: libc6 (>= {needed_glibc(app)}), libegl1, libgl1, libwayland-client0, libwayland-cursor0, libwayland-egl1, libxcb1, fontconfig-config, xkb-data
Section: science
Priority: optional
Homepage: https://github.com/adipol-ph/beat
Description: Measure the spin of a model pulsar
 Basic Experiment for Astronomical Timing: shows the light of a spinning model
 pulsar and finds its spin period. A simulated pulsar is included.
""")
    for path in tree.rglob("*"):   # whatever the builder's own settings are
        if not path.is_symlink():
            path.chmod(0o755 if path.is_dir() or path.stat().st_mode & 0o100 else 0o644)
    for script in ("postinst", "postrm"):
        (tree / "DEBIAN" / script).chmod(0o755)
    tree.chmod(0o755)
    package = DIST / f"{PACKAGE}_{__version__}_amd64.deb"
    subprocess.run(["dpkg-deb", "--root-owner-group", "-Zxz", "--build", str(tree), str(package)],
                   check=True)
    return package


def build_setup(app: Path) -> Path:
    folders = [Path(os.environ.get(name, ".")) for name in ("ProgramFiles(x86)", "ProgramFiles")]
    folders.append(Path(os.environ.get("LOCALAPPDATA", ".")) / "Programs")
    compiler = next((str(folder / "Inno Setup 6/ISCC.exe") for folder in folders
                     if (folder / "Inno Setup 6/ISCC.exe").exists()), shutil.which("iscc"))
    if compiler is None:
        sys.exit("Inno Setup 6 was not found. Get it from https://jrsoftware.org/isdl.php")
    subprocess.run([compiler, f"/DVersion={__version__}", f"/DApp={app}", f"/DOutput={DIST}",
                    f"/DIcon={BUILD / 'beat.ico'}", str(ROOT / "packaging/windows.iss")], check=True)
    return DIST / f"BEAT-{__version__}-setup.exe"


if __name__ == "__main__":
    shutil.rmtree(BUILD, ignore_errors=True)
    BUILD.mkdir(parents=True)
    DIST.mkdir(exist_ok=True)
    gui = QtGui.QGuiApplication([])
    folder = build_app()
    installer = build_setup(folder) if WINDOWS else build_deb(folder)
    print(f"\n{installer}  ({installer.stat().st_size / 1e6:.0f} MB)")
