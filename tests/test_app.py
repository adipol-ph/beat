import os
import re
import subprocess
import sys
import time
from types import SimpleNamespace

import numpy as np
import pytest
from PySide6 import QtCore, QtGui, QtTest, QtWidgets

from beat.desktop import app as beat_app, widgets
from beat.desktop.launcher import install_launcher
from beat.desktop.texts import TEXTS
from beat.signal.signal import gaussian_pulses


@pytest.fixture(scope="session")
def qt():
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    app.setOrganizationName("BEAT-tests")
    app.setApplicationName("BEAT-tests")
    if sys.platform == "win32":
        app.setFont(QtGui.QFont("Segoe UI"))
    beat_app.match_thai_font(app)
    return app


@pytest.fixture
def open_window(qt, tmp_path, monkeypatch):
    """Open windows with their own settings file and no real serial ports."""
    QtCore.QSettings.setPath(QtCore.QSettings.Format.NativeFormat,
                             QtCore.QSettings.Scope.UserScope, str(tmp_path))
    monkeypatch.setattr(widgets.list_ports, "comports", lambda: [])
    QtCore.QSettings().clear()   # Windows keeps them in the registry, whatever the path
    QtCore.QSettings().setValue("language", "en")
    windows = []

    def _open(port=None):
        windows.append(beat_app.BeatWindow(port))
        windows[-1].show()
        return windows[-1]

    yield _open
    for window in windows:
        window.close()


def wait_for(qt, condition, timeout=5.0):
    deadline = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < deadline, "the window did not reach the expected state"
        qt.processEvents()
        time.sleep(0.005)


def receiver_lines(seconds, period):
    t = np.arange(int(seconds / 0.02048)) * 0.02048
    x = gaussian_pulses(t, period=period, width=0.06)
    return b"\n" + b"".join(b"%d,%.2f\n" % (ti * 1e6, xi) for ti, xi in zip(t, x))


def test_simulated_pulsar(qt, open_window):
    window = open_window()
    assert window.source_box.currentData() == beat_app.SIMULATED
    assert not window.port_box.isVisible()
    window.start_button.click()
    window.hub._start_wall -= 11   # as if it had been running for 11 seconds
    wait_for(qt, lambda: window.status.text() == "Pulsar found.")
    assert float(window.period_label.text().split()[0]) == pytest.approx(0.5, abs=0.005)
    assert window.spin_marker.isVisible()

    window.start_button.click()
    assert window.hub is None and window.start_button.text() == "Start"


def test_esp32_pulsar_then_unplugged(qt, open_window, esp32):
    window = open_window(esp32.port)
    assert window.source_box.currentData() == beat_app.ESP32 and window.port_box.isVisible()
    window.start_button.click()
    esp32.send(receiver_lines(seconds=6, period=0.722))
    wait_for(qt, lambda: window.status.text() == "Pulsar found.")
    assert float(window.period_label.text().split()[0]) == pytest.approx(0.722, abs=0.007)

    esp32.unplug()
    wait_for(qt, lambda: "Lost the connection" in window.status.text())
    assert window.hub is None and window.start_button.text() == "Start"


def test_lock_in_receiver_shows_millivolts_and_warns_when_swamped(qt, open_window, esp32):
    window = open_window(esp32.port)
    window.start_button.click()
    t = np.arange(300) * 0.02048
    x = gaussian_pulses(t, period=0.722, width=0.06, amp=0.004, baseline=0.0002)
    lines = [b"%d,%.6f," % (ti * 1e6, xi) for ti, xi in zip(t, x)]
    esp32.send(b"\n" + b"".join(line + b"2.100\n" for line in lines))
    wait_for(qt, lambda: window.status.text() == "Pulsar found.")
    assert window.height_label.text().endswith("mV")
    assert 3 < float(window.height_label.text().split()[0]) < 4.5
    esp32.send(b"%d,0.000100,0.000\n" % (t[-1] * 1e6 + 20480))
    wait_for(qt, lambda: "Too much light" in window.status.text())


def test_steady_beam_can_be_aimed_before_spinning(qt, open_window, esp32):
    window = open_window(esp32.port)
    window.start_button.click()
    esp32.send(b"\n" + b"".join(b"%d,%.6f,2.100\n" % (i * 20480, 0.004 + 1e-4 * (i % 2)) for i in range(300)))
    wait_for(qt, lambda: "Steady beam found" in window.status.text())
    assert window.height_label.text() == "4.1 mV" and window.period_label.text() == "–"


def test_silent_receiver_is_not_shown_as_current(qt, open_window, esp32, monkeypatch):
    monkeypatch.setattr(beat_app, "SILENCE_S", 0.5)
    window = open_window(esp32.port)
    window.start_button.click()
    wait_for(qt, lambda: "Nothing readable" in window.status.text())
    esp32.send(receiver_lines(seconds=6, period=0.722))
    wait_for(qt, lambda: window.status.text() == "Pulsar found.")
    wait_for(qt, lambda: "stopped sending" in window.status.text())
    assert window.period_label.text() == "–"


def test_no_port_and_missing_port_are_explained(open_window):
    window = open_window()
    window.source_box.setCurrentIndex(window.source_box.findData(beat_app.ESP32))
    window.start_button.click()
    assert "No USB serial port" in window.status.text() and window.hub is None
    window = open_window("/dev/does-not-exist")
    window.start_button.click()
    assert "Could not open /dev/does-not-exist" in window.status.text() and window.hub is None


def test_switching_source_while_running(qt, open_window, esp32):
    window = open_window(esp32.port)
    window.start_button.click()
    window.source_box.setCurrentIndex(window.source_box.findData(beat_app.SIMULATED))
    assert isinstance(window.hub, beat_app.SimSignalHub)
    assert window.start_button.text() == "Stop"


def test_choices_are_remembered(open_window, esp32):
    window = open_window(esp32.port)
    window.start_button.click()
    window.close()
    assert open_window().source_box.currentData() == beat_app.ESP32


def test_launcher_entry(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    text = install_launcher().read_text()
    icon = next(line for line in text.splitlines() if line.startswith("Icon="))
    assert "-m beat.desktop" in text
    assert QtCore.QFile.exists(icon.removeprefix("Icon="))


def lock_in_lines(seconds, period, amp=0.004, start=0.0, level=2.5):
    t = start + np.arange(int(seconds / 0.02)) * 0.02
    x = gaussian_pulses(t, period=period, width=0.03, amp=amp, baseline=0.0002)
    return b"".join(b"%d,%.6f,%.3f\n" % (ti * 1e6, xi, level) for ti, xi in zip(t, x))


def test_both_screens_show_the_live_signal_and_the_choice_is_remembered(qt, open_window):
    window = open_window()
    assert window.source_box.isVisible() and not window.star.isVisible()   # first start: Setup
    window.screens.button(beat_app.SHOW).click()
    qt.processEvents()
    assert window.live_plot.isVisible() and window.star.isVisible() and window.stack_plot.isVisible()
    assert not window.source_box.isVisible() and not window.height_label.isVisible()
    window.close()
    window = open_window()
    assert window.star.isVisible()
    window.screens.button(beat_app.SETUP).click()
    qt.processEvents()
    assert window.live_plot.isVisible() and window.height_label.isVisible()


def test_everything_on_the_screens_follows_the_pulsar(qt, open_window, esp32):
    window = open_window(esp32.port)
    window.start_button.click()
    esp32.send(b"\n" + lock_in_lines(12, 0.97))
    wait_for(qt, lambda: window.status.text() == "Pulsar found.")
    wait_for(qt, lambda: window.quality_label.text() == "Strong")
    assert "times as far away" in window.quality_note.text()
    assert window.light_label.text() == "19%"
    assert sum(curve.isVisible() for curve in window.stack_plot._curves) >= 9
    assert window.scale._period == pytest.approx(0.97, abs=0.003)
    assert window.history_plot.line.yData[-1] == pytest.approx(0.97, abs=0.003)
    assert window.star._phase is not None


def test_best_signal_strength_can_be_reset(qt, open_window, esp32):
    window = open_window(esp32.port)

    def best():
        words = window.best_label.text().split()   # "Best so far: 19.9 mV"
        return float(words[3]) if words else 0.0

    window.start_button.click()
    esp32.send(b"\n" + lock_in_lines(3, 0.97, amp=0.020))
    wait_for(qt, lambda: best() == pytest.approx(20, abs=0.5))
    esp32.send(lock_in_lines(3, 0.97, amp=0.005, start=3))
    wait_for(qt, lambda: float(window.height_label.text().split()[0]) == pytest.approx(5, abs=0.5))
    assert best() == pytest.approx(20, abs=0.5)
    window.best_button.click()
    wait_for(qt, lambda: best() == pytest.approx(5, abs=0.5))


def test_star_points_at_the_viewer_when_the_pulse_arrives(qt):
    star = widgets.StarView()
    star.set_phase(0.0)
    assert star.beam_direction() == pytest.approx([0, 0, 1], abs=1e-9)
    star.set_phase(0.5)
    assert star.beam_direction()[2] < 0


def test_star_is_in_step_with_the_signal(qt, open_window):
    window = open_window()
    window.hub = hub = beat_app.SimSignalHub()
    hub.period_s, hub._arrivals = 2.0, np.array([5.0, np.nan, 9.0])
    window._newest, window._newest_wall = 9.4, 100.0
    window._turn_star(now=100.1)   # 0.5 s after the last pulse, a quarter of a turn
    assert window.star._phase == pytest.approx(0.25)
    window._turn_star(now=110.0)   # nothing arrives any more
    assert window.star._phase is None
    window.hub = None


def test_recording_contains_every_reading(qt, open_window, esp32, tmp_path, monkeypatch):
    monkeypatch.setattr(QtCore.QStandardPaths, "writableLocation", lambda _: str(tmp_path))
    window = open_window(esp32.port)
    assert not window.record_button.isEnabled()
    window.start_button.click()
    window.record_button.click()
    esp32.send(b"\n" + lock_in_lines(2, 0.5, start=7))
    wait_for(qt, lambda: "2 s so far" in window.record_note.text())
    window.start_button.click()   # stopping also ends the recording
    path, = (tmp_path / "BEAT").glob("beat-*.csv")
    assert path.name in window.record_note.text() and window.record_button.text() == "Record"
    t, x = np.loadtxt(path, delimiter=",", skiprows=1).T
    assert t == pytest.approx(np.arange(100) * 0.02)
    assert x == pytest.approx(gaussian_pulses(7 + t, 0.5, 0.03, 0.004, 0.0002), abs=1e-6)


def test_recording_problem_is_explained(open_window, esp32, tmp_path, monkeypatch):
    (tmp_path / "BEAT").write_text("a file, not a folder")
    monkeypatch.setattr(QtCore.QStandardPaths, "writableLocation", lambda _: str(tmp_path))
    window = open_window(esp32.port)
    window.start_button.click()
    window.record_button.click()
    assert "Could not save" in window.record_note.text()
    assert not window.record_button.isChecked() and window.hub is not None


def everything_written_in(window):
    """Return every text in the window, always in the same order."""
    texts = [w.text() for kind in (QtWidgets.QLabel, QtWidgets.QPushButton)
             for w in window.findChildren(kind)]
    texts += [window.source_box.itemText(i) for i in range(window.source_box.count())]
    texts += [window.port_box.placeholderText(), window.scale._title,
              window.spin_marker.label.format, window.best_line.label.format]
    for plot in window.findChildren(widgets.BasePlot):
        item = plot.getPlotItem()
        texts += [item.titleLabel.text, item.getAxis("bottom").labelText, item.getAxis("left").labelText]
    return texts


@pytest.mark.parametrize("name", TEXTS)
def test_thai_text_matches_the_english_one(name):
    english, thai = TEXTS[name]
    fields = r"{[^}]*}|/?[a-z_]*usermod[^,แ]*USER"
    assert sorted(re.findall(fields, english)) == sorted(re.findall(fields, thai))
    assert re.search("[ก-๙]", thai) or name == "esp32"


def test_switching_the_language_translates_everything_and_keeps_running(qt, open_window, esp32):
    window = open_window(esp32.port)
    window.start_button.click()
    esp32.send(b"\n" + lock_in_lines(12, 0.97))
    wait_for(qt, lambda: window.quality_label.text() == "Strong")
    hub, english = window.hub, everything_written_in(window)

    window.language_box.setCurrentIndex(window.language_box.findData("th"))
    thai = everything_written_in(window)
    same = {en for en, th in zip(english, thai) if en == th and re.search("[a-z]{3}", en)}
    assert same == {"Language / ภาษา", "Model Pulsar (ESP32)"}
    assert window.status.text() == "พบพัลซาร์แล้ว" and window.hub is hub

    window.language_box.setCurrentIndex(window.language_box.findData("en"))
    assert everything_written_in(window) == english


def test_language_is_chosen_on_setup_and_remembered(qt, open_window):
    window = open_window()
    assert window.language_box.isVisible()
    window.language_box.setCurrentIndex(window.language_box.findData("th"))
    window.screens.button(beat_app.SHOW).click()
    assert not window.language_box.isVisible()
    window.close()
    window = open_window()
    assert window.start_button.text() == "เริ่ม" and window.language_box.currentText() == "ไทย"


@pytest.mark.parametrize("country, start", [("th_TH", "เริ่ม"), ("en_GB", "Start"), ("de_DE", "Start")])
def test_first_start_uses_the_language_of_the_computer(open_window, country, start):
    QtCore.QSettings().remove("language")
    before = QtCore.QLocale()
    QtCore.QLocale.setDefault(QtCore.QLocale(country))
    try:
        assert open_window().start_button.text() == start
    finally:
        QtCore.QLocale.setDefault(before)


def test_window_keeps_its_size_when_the_screen_changes(qt, open_window):
    window = open_window()
    size = window.size()
    for screen in (beat_app.SHOW, beat_app.SETUP, beat_app.SHOW):
        window.screens.button(screen).click()
        qt.processEvents()
        assert window.size() == size


FULL_HD, UHD, LAPTOP = (1920, 1080), (3840, 2160), (1366, 700)
HALVES = [(960, 1010), (1920, 2100), (683, 700)]   # of the same screens, without the title bar


def resized(qt, window, size, screen=beat_app.SHOW):
    window.resize(*size)
    window.screens.button(screen).click()
    qt.processEvents()
    qt.processEvents()
    return window


@pytest.mark.parametrize("language", ["en", "th"])
@pytest.mark.parametrize("text_size", [50, 100, 150])
@pytest.mark.parametrize("size", [FULL_HD, UHD, LAPTOP, *HALVES, (1920, 520), (600, 400)])
def test_everything_fits_in_any_window(qt, open_window, size, text_size, language):
    window = open_window()
    window.language_box.setCurrentIndex(window.language_box.findData(language))
    window.text_size.set_value(text_size)
    for screen in (beat_app.SHOW, beat_app.SETUP):
        resized(qt, window, size, screen)
        assert window.size().toTuple() == size
        needed = window._outer.minimumSize()
        assert needed.width() <= size[0] and needed.height() <= size[1]


def test_half_a_screen_gets_the_tall_layout(qt, open_window):
    window = open_window()
    for size in (FULL_HD, *HALVES, UHD, LAPTOP):   # also back again
        for screen in (beat_app.SHOW, beat_app.SETUP):
            resized(qt, window, size, screen)
            page = window._pages[screen]
            if size in HALVES:
                assert window.side.geometry().bottom() < page.geometry().top()
            else:
                assert window.side.geometry().left() > page.geometry().right()
            assert window.live_plot.isVisible() and window.live_plot.parent() is page


def test_everything_grows_with_the_screen(qt, open_window):
    window = open_window()
    for size, zoom in ((FULL_HD, 1080 / 760), (UHD, 2160 / 760)):
        resized(qt, window, size)
        assert window.period_label.font().pixelSize() == round(60 * zoom)
        assert window.live_plot.line.opts["pen"].widthF() == pytest.approx(zoom)
        assert window.live_plot.getAxis("left").style["tickFont"].pixelSize() == round(12 * zoom)


def test_size_buttons(qt, open_window):
    window = resized(qt, open_window(), FULL_HD, beat_app.SETUP)
    text, line = window.status.font().pixelSize(), window.live_plot.line.opts["pen"].widthF()
    window.text_size.less.click()
    window.text_size.less.click()
    assert window.text_size.number.text() == "80%"
    assert window.status.font().pixelSize() == pytest.approx(0.8 * text, abs=0.6)
    window.text_size.number.click()
    assert window.status.font().pixelSize() == text

    for _ in range(3):
        window.line_width.more.click()
    assert window.line_width.number.text() == "200%"
    assert window.live_plot.line.opts["pen"].widthF() == pytest.approx(2 * line)
    assert window.status.font().pixelSize() == text


def test_size_keys_work_on_the_show_screen(qt, open_window):
    window = resized(qt, open_window(), FULL_HD)
    window.activateWindow()
    qt.processEvents()
    keys, control = QtCore.Qt.Key, QtCore.Qt.KeyboardModifier.ControlModifier
    QtTest.QTest.keyClick(window, keys.Key_Minus, control)
    QtTest.QTest.keyClick(window, keys.Key_Up, control)
    assert (window.text_size.value, window.line_width.value) == (90, 125)
    QtTest.QTest.keyClick(window, keys.Key_0, control)
    assert (window.text_size.value, window.line_width.value) == (100, 100)


def test_sizes_are_remembered(qt, open_window):
    window = open_window()
    window.text_size.set_value(80)
    window.line_width.set_value(150)
    window.close()
    window = open_window()
    assert (window.text_size.value, window.line_width.value) == (80, 150)
    assert window._look == (pytest.approx(0.8), 1.5)


def test_text_stops_growing_when_the_window_is_full(qt, open_window):
    window = open_window()
    window.text_size.set_value(150)
    resized(qt, window, HALVES[0], beat_app.SETUP)
    in_use = int(window.text_size.number.text().rstrip("%"))
    assert 100 <= in_use < 150 and not window.text_size.more.isEnabled()
    before, _ = window._look
    window.text_size.less.click()   # one click is enough to make a change
    assert window.text_size.value < in_use
    assert window._look[0] < before


def test_noisy_line_looks_like_an_ordinary_one(qt):
    x = np.linspace(-10, 0, 500)
    y = np.random.default_rng(0).normal(0, 1, x.size)
    pictures = []
    for noisy in (True, False):
        plot = widgets.Plot((-10, 0), noisy=noisy)
        plot.resize(900, 300)
        plot.set_look(1.5, 1.0)
        plot.show_data(x, y)
        image = plot.grab().toImage().convertToFormat(QtGui.QImage.Format.Format_Grayscale8)
        pictures.append(np.array(image.constBits(), float).reshape(300, -1))
    ink = np.abs(pictures[1] - np.median(pictures[1])).mean()
    assert np.abs(pictures[0] - pictures[1]).mean() < 0.1 * ink


@pytest.mark.parametrize("language", ["en", "th"])
@pytest.mark.parametrize("width, all_shown", [(700, True), (580, True), (400, False)])   # 580: at first start
def test_pulsar_names_do_not_overlap(qt, width, all_shown, language):
    texts = widgets.Texts()
    texts.set_language(language)
    scale = widgets.PulsarScale(texts)
    scale.resize(width, scale.HEIGHT)
    picture = QtGui.QPixmap(10, 10)
    painter = QtGui.QPainter(picture)
    names = scale.names_that_fit(painter)
    metrics = QtGui.QFontMetricsF(widgets.sized_font(12))
    painter.end()
    assert (len(names) == len(widgets.REAL_PULSARS)) == all_shown
    records = {texts.get(name) for name in ("fastest_known", "first_discovered", "slowest_known")}
    assert records | {"Crab"} <= {name for _, _, _, name, _ in names}
    for above in (True, False):
        row = sorted((middle, 0.5 * metrics.horizontalAdvance(name), x)
                     for x, middle, up, name, _ in names if up == above)
        assert all(x2 - half2 > x1 + half1 for (x1, half1, _), (x2, half2, _) in zip(row, row[1:]))
        assert all(abs(x - middle) <= half + 8 for middle, half, x in row)   # still at its pulsar
        assert row[0][0] - row[0][1] >= 0 and row[-1][0] + row[-1][1] <= width


def test_scale_names_the_record_holders(qt):
    names = dict(widgets.REAL_PULSARS)
    assert names["fastest_known"] == min(names.values()) and names["slowest_known"] == max(names.values())
    assert set(widgets.NAMES_FIRST) == set(names)
    for name, pulsar in (("fastest_known", "J1748−2446ad"), ("first_discovered", "B1919+21"),
                         ("slowest_known", "J0901−4046")):
        assert all(text.endswith(f" ({pulsar})") for text in TEXTS[name])


@pytest.mark.parametrize("error, message", [
    ("[Errno 13] could not open port /dev/ttyUSB0: [Errno 13] Permission denied: '/dev/ttyUSB0'", "no_permission"),
    ("[Errno 11] Could not exclusively lock port /dev/ttyUSB0: [Errno 11] Resource busy", "port_in_use"),
    # Mac
    ("[Errno 16] could not open port /dev/cu.usbserial-10: [Errno 16] Resource busy: '/dev/cu.usbserial-10'", "port_in_use"),
    # Windows, whose explanation is in its own language
    ("could not open port 'COM3': PermissionError(13, 'การเข้าถึงถูกปฏิเสธ', None, 5)", "port_in_use"),
    ("could not open port 'COM3': FileNotFoundError(2, 'File not found', None, 2)", "cannot_open"),
])
def test_port_errors_on_every_system(error, message):
    assert beat_app.BeatWindow._explain_open_error(OSError(error)) == message


@pytest.mark.parametrize("device, product, description, shown", [
    ("/dev/ttyUSB0", "USB Serial", "USB Serial", "ttyUSB0  (USB Serial)"),
    ("COM3", None, "USB-SERIAL CH340 (COM3)", "COM3  (USB-SERIAL CH340)"),
])
def test_port_names_on_linux_and_windows(qt, monkeypatch, device, product, description, shown):
    port = SimpleNamespace(device=device, product=product, description=description, vid=0x1a86)
    monkeypatch.setattr(widgets.list_ports, "comports", lambda: [port])
    assert widgets.PortPicker().itemText(0) == shown


def test_thai_font_comes_with_the_app(qt):
    before = qt.font()
    beat_app.match_thai_font(qt)
    layout = QtGui.QTextLayout("1.03 รอบต่อวินาที", qt.font())
    layout.beginLayout()
    layout.createLine().setLineWidth(1000)
    layout.endLayout()
    used = {run.rawFont().familyName() for run in layout.glyphRuns()}
    qt.setFont(before)
    assert used == {QtGui.QFontInfo(before).family(), "Noto Sans Thai"}


def test_self_test(tmp_path):
    picture = tmp_path / "window.png"
    environment = {**os.environ, "XDG_CONFIG_HOME": str(tmp_path)}
    subprocess.run([sys.executable, "-m", "beat.desktop", "--self-test", picture], check=True,
                   timeout=60, env=environment)
    assert QtGui.QImage(str(picture)).width() >= 1200
