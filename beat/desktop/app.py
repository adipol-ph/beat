"""
BEAT desktop window.

Two screens for a simulated pulsar or the ESP32 receiver: "Show" explains the
pulsar to visitors, "Setup" helps to aim the hardware and to record the signal.
"""

import argparse
from collections import deque
from functools import partial
from importlib.resources import files
from pathlib import Path
import signal
import sys
import time
from typing import Optional

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from beat import __version__
from beat.desktop.launcher import APP_ID, install_launcher, is_in_menu
from beat.desktop.recording import Recording
from beat.desktop.texts import LANGUAGES, Texts
from beat.desktop.widgets import (
    PANEL, SIGNAL, SURFACE, TEXT, TEXT_MUTED, Plot, PortPicker, PulsarScale, PulseStack, StarView,
    Stepper, sized_font)
from beat.signal.signal import MIN_SPAN_S, BaseSignalHub, ESP32SerialHub, SimSignalHub

SIMULATED, ESP32 = "simulated", "esp32"
SHOW, SETUP = 0, 1

FRAME_MS = 40              # redraw 25 times a second
READOUT_INTERVAL_S = 0.2   # numbers change more slowly, so they can be read
LIVE_SECONDS = 10.0        # length of the live signal plot
SPECTRUM_MAX_HZ = 10.0
PROFILE_PHASES = (0.25, 0.75)   # a closer look at the pulse; the pulse stack shows the whole turn
STACK_TURNS = 24           # turns in the pulse stack
AIMING_SECONDS = 60.0      # length of the signal strength plot
METER_V = (1e-4, 3.3)      # signal strengths at the two ends of the meter, which is logarithmic
DARK_V, SWAMPED_V = 3.0, 0.4   # receiver's average level in the dark, and when room light saturates it
SILENCE_S = 4.0            # warn if the port sends nothing for this long

RESOURCES = files("beat.desktop")
SELF_TEST_SECONDS = 30.0   # time allowed to find the simulated pulsar

# Window sizes, in pixels, for which everything is drawn at its original size. Other windows
# use the layout that fits better, wide or tall, and scale it.
WIDE, TALL = (1200, 760), (800, 1040)
SMALLEST_ZOOM = 0.5
TEXT_SIZES = (50, 60, 70, 80, 90, 100, 110, 120, 130, 140, 150)   # percent
LINE_WIDTHS = (50, 75, 100, 125, 150, 200, 250, 300, 400)


def style(zoom: float) -> str:
    """Return the style sheet with all sizes multiplied by `zoom`."""
    def px(size):
        return f"{max(round(size * zoom), 1)}px"

    arrow = Path(str(RESOURCES / "arrow.svg")).as_posix()   # Qt wants / on Windows, too
    bar = max(round(4 * zoom), 1)   # half its height; corners rounder than that turn square
    return f"""
QWidget {{ background: {SURFACE}; color: {TEXT}; font-size: {px(14)}; }}
#panel, #panel QLabel, #panel StarView, #block {{ background: {PANEL}; }}
#panel {{ border-radius: {px(8)}; }}
#caption, #status {{ color: {TEXT_MUTED}; }}
#period, #height {{ font-size: {px(60)}; font-weight: 600; }}
#value {{ font-size: {px(28)}; font-weight: 600; }}
QComboBox, QPushButton {{ background: #333333; border: {px(1)} solid #4a4a4a;
    border-radius: {px(6)}; padding: {px(8)} {px(12)}; }}
QComboBox::drop-down {{ border: none; background: transparent; width: {px(28)}; }}
QComboBox::down-arrow {{ image: url("{arrow}"); width: {px(12)}; height: {px(12)}; }}
QComboBox QAbstractItemView {{ background: #333333; }}
QComboBox:focus, QPushButton:focus {{ border-color: {TEXT}; }}
QComboBox:disabled, QPushButton:disabled {{ color: {TEXT_MUTED}; }}
#screen:checked {{ background: {TEXT}; border-color: {TEXT}; color: {SURFACE}; font-weight: 600; }}
#step {{ padding: {px(6)} 0; min-width: {px(34)}; font-size: {px(16)}; }}
#step:disabled {{ color: #5a5a5a; }}
#number {{ padding: {px(6)} 0; background: transparent; border-color: transparent; }}
#number:focus {{ border-color: {TEXT}; }}
#start {{ background: #1b64be; border-color: #1b64be; font-size: {px(16)}; font-weight: 600;
    padding: {px(12)}; }}
#start:checked {{ background: #333333; border-color: #4a4a4a; }}
#start:focus {{ border-color: {TEXT}; }}
QProgressBar {{ background: #333333; border: none; border-radius: {bar}px;
    min-height: {2 * bar}px; max-height: {2 * bar}px; }}
QProgressBar::chunk {{ background: {SIGNAL}; border-radius: {bar}px; }}
"""


class BeatWindow(QtWidgets.QMainWindow):
    """
    Main window.

    Parameters
    ----------
    port : str, optional
        Serial port to use, as given on the command line. Selects the ESP32 source.
    """

    def __init__(self, port: Optional[str] = None):
        super().__init__()
        self.hub: Optional[BaseSignalHub] = None
        self._newest: Optional[float] = None   # time stamp of the latest sample...
        self._newest_wall = 0.0                # ...and when it arrived
        self._last_readout_wall = 0.0
        self._strengths: deque = deque()       # (time, signal strength) for the aiming plot
        self._best: Optional[float] = None     # greatest signal strength so far
        self._recording: Optional[Recording] = None
        self.texts = Texts()
        self._last_unit = (1, "V")

        self.setWindowTitle(f"BEAT {__version__}")
        self.setMinimumSize(600, 400)   # small enough for half of any screen
        self.resize(*WIDE)
        self._fitted = None                    # what the sizes were last worked out for
        self._look = None                      # zoom and line width in use
        self._fit_timer = QtCore.QTimer(self, singleShot=True, interval=0)
        self._fit_timer.timeout.connect(self._fit)
        self._build(port)
        self._restore_choices(port)

        self.source_box.currentIndexChanged.connect(self._source_changed)
        self.port_box.currentIndexChanged.connect(self._restart)
        self.start_button.toggled.connect(self._start_toggled)
        self.record_button.clicked.connect(self._record_clicked)
        self.best_button.clicked.connect(self._forget_best)
        self.screens.idClicked.connect(self._show_screen)
        self.language_box.currentIndexChanged.connect(self._language_changed)
        self.text_size.changed.connect(self._size_changed)
        self.line_width.changed.connect(self._size_changed)
        for keys, action in (("F11", self._toggle_fullscreen), ("Escape", self.showNormal),
                             ("Ctrl++", partial(self.text_size.step, 1)),
                             ("Ctrl+=", partial(self.text_size.step, 1)),
                             ("Ctrl+-", partial(self.text_size.step, -1)),
                             ("Ctrl+0", self._reset_sizes),
                             ("Ctrl+Up", partial(self.line_width.step, 1)),
                             ("Ctrl+Down", partial(self.line_width.step, -1))):
            QtGui.QShortcut(QtGui.QKeySequence(keys), self, action)
        if sys.platform == "darwin":   # Control+Command+F, as in other Mac apps, where F11 is taken
            QtGui.QShortcut(QtGui.QKeySequence("Meta+Ctrl+F"), self, self._toggle_fullscreen)

        self._timer = QtCore.QTimer(self, interval=FRAME_MS)
        self._timer.timeout.connect(self._tick)
        self._source_changed()
        self.texts.show(self.status, "press_start")

    # ---- the parts of the window ----
    def _build(self, port: Optional[str]):
        self._build_plots()
        self._build_cards()
        self._build_side(port)
        central = QtWidgets.QWidget()
        self._outer = QtWidgets.QBoxLayout(QtWidgets.QBoxLayout.Direction.LeftToRight, central)
        self._pages, self._grids = {}, {}
        for screen in (SHOW, SETUP):   # only one is visible at a time
            self._pages[screen] = page = QtWidgets.QWidget()
            self._grids[screen] = QtWidgets.QGridLayout(page)
            self._grids[screen].setContentsMargins(0, 0, 0, 0)
            self._outer.addWidget(page, 1)
        self._outer.addWidget(self.side)
        self.setCentralWidget(central)

    @staticmethod
    def _label(text: str = " ", style: str = "") -> QtWidgets.QLabel:
        label = QtWidgets.QLabel(text, objectName=style)
        label.setWordWrap(True)
        label.setAlignment(QtCore.Qt.AlignmentFlag.AlignTop)
        return label

    def _caption(self, name: str) -> QtWidgets.QLabel:
        """Make a small heading with a text from texts.py."""
        label = self._label(style="caption")
        self.texts.show(label, name)
        return label

    @staticmethod
    def _stack(*items, name: str = "block") -> QtWidgets.QFrame:
        """Put widgets below each other. None takes up what is left."""
        block = QtWidgets.QFrame(objectName=name)
        column = QtWidgets.QVBoxLayout(block)
        column.setContentsMargins(0, 0, 0, 0)
        for item in items:
            if item is None:
                column.addStretch(1)
            else:
                column.addWidget(item)
        return block

    def _name_plot(self, plot, title: str, x_axis: str):
        self.texts.show(plot.set_title, title)
        self.texts.show(plot.set_x_label, x_axis)

    def _build_plots(self):
        self.live_plot = Plot((-LIVE_SECONDS, 0), line_width=1, noisy=True)
        self.spectrum_plot = Plot((0, SPECTRUM_MAX_HZ))
        self.profile_plot = Plot(PROFILE_PHASES)
        self.stack_plot = PulseStack(STACK_TURNS)
        self.history_plot = Plot((-BaseSignalHub.HISTORY_S, 0), min_share=0.02)
        self.strength_plot = Plot((-AIMING_SECONDS, 0))
        self.scale = PulsarScale(self.texts)
        self.plots = (self.live_plot, self.spectrum_plot, self.profile_plot, self.stack_plot,
                      self.history_plot, self.strength_plot)
        self._name_plot(self.live_plot, "live_title", "time_axis")
        self._name_plot(self.spectrum_plot, "spectrum_title", "frequency_axis")
        self._name_plot(self.profile_plot, "profile_title", "phase_axis")
        self._name_plot(self.stack_plot, "stack_title", "phase_axis")
        self._name_plot(self.history_plot, "history_title", "time_axis")
        self._name_plot(self.strength_plot, "strength_title", "time_axis")
        self.texts.show(self.stack_plot.set_y_label, "stack_axis")
        self.texts.show(self.history_plot.set_y_label, "period_axis")
        self.texts.show(self.scale.set_title, "scale_title")

        self.spin_marker = pg.InfiniteLine(
            angle=90, label=" ",
            labelOpts={"position": 0.92, "color": TEXT, "anchors": [(0, 0.5), (1, 0.5)]})
        self.texts.show(self.spin_marker.label.setFormat, "spin_marker")
        self.spin_marker.setVisible(False)
        self.spectrum_plot.addItem(self.spin_marker)
        self.best_line = pg.InfiniteLine(
            angle=0, label=" ",
            labelOpts={"position": 0.03, "color": TEXT, "anchors": [(0, 0), (0, 1)]})
        self.texts.show(self.best_line.label.setFormat, "best_marker")
        self.best_line.setVisible(False)
        self.strength_plot.addItem(self.best_line, ignoreBounds=True)

    def _build_cards(self):
        """Make the panels of the Setup screen."""
        self.height_label = self._label("–", "height")
        self.height_label.setWordWrap(False)
        self.height_bar = QtWidgets.QProgressBar(textVisible=False, maximum=1000)
        self.best_label = self._label(style="caption")
        self.best_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignVCenter)
        self.best_button = QtWidgets.QPushButton()
        self.texts.show(self.best_button, "reset_best")
        best = QtWidgets.QHBoxLayout()
        best.addWidget(self.best_label, 1)
        best.addWidget(self.best_button)
        self.strength_card = self._stack(self._caption("strength"), self.height_label,
                                         self.height_bar, name="panel")
        self.strength_card.layout().addLayout(best)
        self.strength_card.layout().addStretch(1)

        self.quality_label = self._label("–", "value")
        self.quality_note = self._label(style="caption")
        self.quality_card = self._stack(self._caption("detection"), self.quality_label,
                                        self.quality_note, None, name="panel")
        self.light_label = self._label("–", "value")
        self.light_note = self._label(style="caption")
        self.light_card = self._stack(self._caption("room_light"), self.light_label,
                                      self.light_note, None, name="panel")
        self.record_button = QtWidgets.QPushButton(checkable=True, enabled=False)
        self.texts.show(self.record_button, "record")
        self.record_note = self._caption("record_hint")
        self.record_card = self._stack(self._caption("recording"), self.record_button,
                                       self.record_note, None, name="panel")

        self.language_box = QtWidgets.QComboBox()
        for code, name in LANGUAGES:
            self.language_box.addItem(name, code)
        self.text_size = Stepper(TEXT_SIZES)
        self.line_width = Stepper(LINE_WIDTHS)
        self.language_block = self._stack(
            self._label("Language / ภาษา", "caption"), self.language_box)   # readable in either
        self.text_block = self._stack(self._caption("text_size"), self.text_size)
        self.line_block = self._stack(self._caption("line_width"), self.line_width)
        self.display_card = QtWidgets.QFrame(objectName="panel")
        QtWidgets.QGridLayout(self.display_card)

    def _build_side(self, port: Optional[str]):
        """Make the panel that is there on both screens."""
        self.screens = QtWidgets.QButtonGroup(self)
        self.switch = QtWidgets.QFrame(objectName="block")
        buttons = QtWidgets.QHBoxLayout(self.switch)
        buttons.setContentsMargins(0, 0, 0, 0)
        for screen, name in ((SHOW, "show"), (SETUP, "setup")):
            button = QtWidgets.QPushButton(objectName="screen", checkable=True)
            self.texts.show(button, name)
            self.screens.addButton(button, screen)
            buttons.addWidget(button)

        self.star = StarView()
        self.period_label = self._label("–", "period")
        self.period_label.setWordWrap(False)
        self.rate_label = self._label(style="caption")
        self.period_block = self._stack(self._caption("spin_period"), self.period_label,
                                        self.rate_label, None)
        self.source_box = QtWidgets.QComboBox()
        for index, source in enumerate((SIMULATED, ESP32)):   # also their names in texts.py
            self.source_box.addItem("", source)
            self.texts.show(partial(self.source_box.setItemText, index), source)
        self.port_caption = self._caption("port")
        self.port_box = PortPicker(port)
        self.texts.show(self.port_box.setPlaceholderText, "no_port")
        self.source_block = self._stack(self._caption("source"), self.source_box,
                                        self.port_caption, self.port_box, None)
        self.start_button = QtWidgets.QPushButton(objectName="start", checkable=True)
        self.texts.show(self.start_button, "start")
        self.status = self._label(style="status")
        self.side = QtWidgets.QFrame(objectName="panel")
        QtWidgets.QGridLayout(self.side)

    # ---- layout ----
    @staticmethod
    def _place(grid: QtWidgets.QGridLayout, columns: tuple, rows: tuple, *places):
        """
        Move widgets to new places in a grid.

        Parameters
        ----------
        grid : QGridLayout
            Grid to fill.
        columns, rows : tuple of int
            How the spare space is shared out.
        *places : tuple
            Widget, row, column, number of rows, number of columns.
        """
        for place in places:
            grid.addWidget(*place)
            place[0].show()   # Qt would do so a little later, too late to measure the layout
        for index in range(8):   # more than any layout has, to clear the previous one
            grid.setColumnStretch(index, columns[index] if index < len(columns) else 0)
            grid.setRowStretch(index, rows[index] if index < len(rows) else 0)

    def _arrange(self, tall: bool):
        """Arrange the current screen for a wide or a tall window."""
        screen = self.screens.checkedId()
        self._pages[SETUP if screen == SHOW else SHOW].hide()
        self._pages[screen].show()
        left_out, first = ((self.source_block, self.star) if screen == SHOW else
                           (self.star, self.source_block))
        left_out.hide()
        grid, side = self._grids[screen], self.side.layout()
        direction = QtWidgets.QBoxLayout.Direction
        self._outer.setDirection(direction.BottomToTop if tall else direction.LeftToRight)
        # The live plot is on both screens, and moves to the one that is shown.
        if screen == SHOW and tall:
            self._place(grid, (1, 1, 1, 1, 1, 1), (3, 3, 3, 1),
                        (self.live_plot, 0, 0, 1, 6),
                        (self.spectrum_plot, 1, 0, 1, 3), (self.stack_plot, 1, 3, 2, 3),
                        (self.profile_plot, 2, 0, 1, 3),
                        (self.scale, 3, 0, 1, 4), (self.history_plot, 3, 4, 1, 2))
        elif screen == SHOW:
            self._place(grid, (1, 1, 1), (3, 3, 2),
                        (self.live_plot, 0, 0, 1, 2), (self.stack_plot, 0, 2, 2, 1),
                        (self.spectrum_plot, 1, 0, 1, 1), (self.profile_plot, 1, 1, 1, 1),
                        (self.scale, 2, 0, 1, 2), (self.history_plot, 2, 2, 1, 1))
        elif tall:
            self._place(grid, (1, 1, 1, 1, 1, 1), (0, 0, 1, 1),
                        (self.strength_card, 0, 0, 1, 3), (self.display_card, 0, 3, 1, 3),
                        (self.quality_card, 1, 0, 1, 2), (self.light_card, 1, 2, 1, 2),
                        (self.record_card, 1, 4, 1, 2),
                        (self.strength_plot, 2, 0, 1, 6),
                        (self.live_plot, 3, 0, 1, 6))
        else:
            self._place(grid, (5, 3, 3, 3), (0, 1, 1),
                        (self.strength_card, 0, 0, 1, 1), (self.quality_card, 0, 1, 1, 1),
                        (self.light_card, 0, 2, 1, 1), (self.record_card, 0, 3, 1, 1),
                        (self.strength_plot, 1, 0, 1, 3), (self.display_card, 1, 3, 1, 1),
                        (self.live_plot, 2, 0, 1, 4))
        text_place, line_place = ((1, 0), (1, 1)) if tall else ((1, 0), (2, 0))
        self._place(self.display_card.layout(), (1, 1) if tall else (1,), (0, 0, 0, 1),
                    (self.language_block, 0, 0, 1, 2 if tall else 1),
                    (self.text_block, *text_place, 1, 1), (self.line_block, *line_place, 1, 1))
        if tall:   # the side panel lies across the top
            self._place(side, (1, 1, 1), (0, 0, 1),
                        (first, 0, 0, 3, 1), (self.period_block, 0, 1, 3, 1),
                        (self.switch, 0, 2, 1, 1), (self.start_button, 1, 2, 1, 1),
                        (self.status, 2, 2, 1, 1))
        else:
            self._place(side, (1,), (0, 10 if screen == SHOW else 0, 0, 1),   # row 3 is empty
                        (self.switch, 0, 0, 1, 1), (first, 1 if screen == SHOW else 4, 0, 1, 1),
                        (self.period_block, 2, 0, 1, 1),
                        (self.start_button, 5, 0, 1, 1), (self.status, 6, 0, 1, 1))
        self._tall = tall

    def _apply_look(self, zoom: float, line_width: float):
        """Scale everything in the window by `zoom`, and the plotted lines by `line_width` too."""
        def px(size):
            return round(size * zoom)

        side_width = 0 if self._tall else px(290)
        self.side.setMinimumWidth(side_width)
        self.side.setMaximumWidth(side_width or 16777215)   # Qt's own "no limit"
        # Room for the longest notes, so nothing moves when they change. Wide lines need fewer.
        for note in (self.status, self.quality_note, self.light_note, self.record_note):
            note.setMinimumHeight(px(62 if self._tall else 84))
        if self._look == (zoom, line_width):
            return
        self._look = (zoom, line_width)
        self.setStyleSheet(style(zoom))
        for panel in (self.strength_card, self.quality_card, self.light_card, self.record_card,
                      self.display_card, self.side):
            panel.layout().setContentsMargins(px(20), px(20), px(20), px(20))
            panel.layout().setSpacing(px(6))
        for block in (self.switch, self.period_block, self.source_block, self.language_block,
                      self.text_block, self.line_block):
            block.layout().setSpacing(px(6))
        self.side.layout().setSpacing(px(12))
        self.display_card.layout().setHorizontalSpacing(px(24))
        self._outer.setContentsMargins(px(12), px(12), px(12), px(12))
        for layout in (self._outer, *self._grids.values()):
            layout.setSpacing(px(12))
        for plot in self.plots:
            plot.set_look(zoom, line_width)
        for line in (self.spin_marker, self.best_line):
            line.setPen(pg.mkPen(TEXT_MUTED, width=1.5 * zoom, style=QtCore.Qt.PenStyle.DashLine))
            line.label.setFont(sized_font(12 * zoom))
        self.star.set_zoom(zoom)
        self.scale.set_zoom(zoom)

    def _room_needed(self) -> QtCore.QSize:
        """Return the smallest size that shows everything, with the sizes just applied."""
        for widget in self.findChildren(QtWidgets.QWidget):
            widget.ensurePolished()   # otherwise Qt applies the style when the window appears
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.LayoutRequest)
        self._outer.activate()
        return self._outer.minimumSize()

    def _fit(self):
        """Choose the layout and the sizes that suit the window."""
        choices = (self.size(), self.screens.checkedId(), self.texts.language,
                   self.text_size.value, self.line_width.value)
        if choices == self._fitted:
            return
        self._fitted = choices
        wide, tall = (min(self.width() / width, self.height() / height)
                      for width, height in (WIDE, TALL))
        self._arrange(tall > wide)
        normal = max(wide, tall)
        wanted = zoom = max(normal * self.text_size.value / 100, SMALLEST_ZOOM)
        for _ in range(4):   # large text may need more room than there is
            self._apply_look(zoom, self.line_width.value / 100)
            needed = self._room_needed()
            room = min(self.width() / needed.width(), self.height() / needed.height())
            if room >= 1 or zoom == SMALLEST_ZOOM:
                break
            zoom = max(0.99 * room * zoom, SMALLEST_ZOOM)
        self.text_size.set_limit(100 * zoom / normal if zoom < wanted else None)

    def _size_changed(self):
        self._fit()
        settings = QtCore.QSettings()
        settings.setValue("text_size", self.text_size.value)
        settings.setValue("line_width", self.line_width.value)

    def _reset_sizes(self):
        self.text_size.reset()
        self.line_width.reset()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_timer.start()

    def _show_screen(self, screen: int):
        self.screens.button(screen).setChecked(True)
        self._fit()

    def _update_source_choices(self):
        """A port is only needed for the ESP32."""
        esp32 = self.source_box.currentData() == ESP32
        self.port_caption.setVisible(esp32)
        self.port_box.setVisible(esp32)

    # ---- remembering the last choices ----
    def _restore_choices(self, port: Optional[str]):
        settings = QtCore.QSettings()
        self.port_box.refresh(prefer=port or settings.value("port"))
        default = ESP32 if self.port_box.count() else SIMULATED
        source = ESP32 if port else settings.value("source", default)
        self.source_box.setCurrentIndex(max(self.source_box.findData(source), 0))
        language = settings.value("language", "th" if computer_is_thai() else "en")
        self.language_box.setCurrentIndex(max(self.language_box.findData(language), 0))
        self._apply_language()
        self.text_size.set_value(int(settings.value("text_size", 100)))
        self.line_width.set_value(int(settings.value("line_width", 100)))
        self._show_screen(SHOW if settings.value("screen") == "show" else SETUP)

    def _save_choices(self):
        settings = QtCore.QSettings()
        settings.setValue("source", self.source_box.currentData())
        if self.port_box.currentData():
            settings.setValue("port", self.port_box.currentData())

    def _save_screen(self):
        QtCore.QSettings().setValue(
            "screen", "show" if self.screens.checkedId() == SHOW else "setup")

    # ---- language ----
    def _language_changed(self):
        self._apply_language()
        QtCore.QSettings().setValue("language", self.texts.language)

    def _apply_language(self):
        self.texts.set_language(self.language_box.currentData())
        self._label_y_axes()
        if self._look is not None:   # not while the window is being made
            self._fit()

    def _label_y_axes(self):
        for plot, name in ((self.live_plot, "signal_axis"), (self.spectrum_plot, "power_axis"),
                           (self.profile_plot, "mean_signal_axis"),
                           (self.strength_plot, "strength_axis")):
            plot.set_y_label(self.texts.get(name, unit=self._unit()[1]))

    # ---- controls ----
    def _source_changed(self):
        self._update_source_choices()
        self._restart()

    def _restart(self):
        if self.hub is not None:
            self.stop()
            self.start()

    def _start_toggled(self, on: bool):
        if on:
            self.start()
        else:
            self.stop("stopped")

    def _toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def start(self):
        """Start recording from the selected source."""
        if self.source_box.currentData() == ESP32:
            if self.port_box.currentData() is None:
                self.port_box.refresh()
            port = self.port_box.currentData()
            if port is None:
                self.stop("plug_in")
                return
            hub = ESP32SerialHub(port, stack_turns=STACK_TURNS)
        else:
            hub = SimSignalHub(stack_turns=STACK_TURNS)

        try:
            hub.start()
        except OSError as error:
            self.stop(self._explain_open_error(error), port=port)
            return
        self.hub = hub
        self._save_choices()
        self._newest, self._newest_wall = None, time.perf_counter()
        self._last_readout_wall = 0.0
        self._strengths.clear()
        self._forget_best()
        self._set_running(True)
        self._timer.start()

    def stop(self, message: Optional[str] = None, **values):
        """Stop listening, leave the last plots on screen and show a message from texts.py."""
        self._timer.stop()
        self._stop_recording()
        if self.hub is not None:
            self.hub.stop()
            self.hub = None
        self._set_running(False)
        if message:
            self.texts.show(self.status, message, **values)
        else:
            self.texts.clear(self.status)

    def _set_running(self, running: bool):
        self.start_button.blockSignals(True)
        self.start_button.setChecked(running)
        self.start_button.blockSignals(False)
        self.texts.show(self.start_button, "stop" if running else "start")
        self.record_button.setEnabled(running)

    @staticmethod
    def _explain_open_error(error: OSError) -> str:
        if "Permission denied" in str(error):
            return "no_permission"
        # Another BEAT; another program on Windows; another program on a Mac.
        if any(text in str(error) for text in ("exclusively lock", "PermissionError(13", "Resource busy")):
            return "port_in_use"
        return "cannot_open"

    # ---- recording to a file ----
    def _record_clicked(self, on: bool):
        if not on:
            self._stop_recording()
            return
        documents = QtCore.QStandardPaths.StandardLocation.DocumentsLocation
        folder = Path(QtCore.QStandardPaths.writableLocation(documents)) / "BEAT"
        try:
            self._recording = Recording(folder)
        except OSError as error:
            self.record_button.setChecked(False)
            self.texts.show(self.record_note, "record_no_file", folder=folder, reason=error.strerror)
            return
        self.texts.show(self.record_button, "stop_recording")

    def _record(self, t: np.ndarray, x: np.ndarray):
        try:
            self._recording.add(t, x)
        except OSError as error:
            self._stop_recording()
            self.texts.show(self.record_note, "record_stopped", reason=error.strerror)
            return
        self.texts.show(self.record_note, "record_progress", seconds=self._recording.seconds)

    def _stop_recording(self):
        if self._recording is None:
            return
        self._recording.close()
        path, seconds = self._recording.path, self._recording.seconds
        self._recording = None
        self.record_button.setChecked(False)
        self.texts.show(self.record_button, "record")
        folder = str(path.parent)
        if sys.platform != "win32":   # shorter, but not a way to write paths on Windows
            folder = folder.replace(str(Path.home()), "~", 1)
        self.texts.show(self.record_note, "record_saved", seconds=seconds, name=path.name,
                        folder=folder)

    # ---- live updates ----
    def _unit(self) -> tuple:
        """Return the factor and the unit for showing signals; the lock-in receiver's are small."""
        if self.hub is not None:   # after a stop, the plots keep their last unit
            self._last_unit = (1000, "mV") if self.hub.zero_is_dark else (1, "V")
        return self._last_unit

    def _tick(self):
        try:
            t_new, x_new = self.hub.pull()
        except OSError:
            self.stop("disconnected")
            return
        if self._recording is not None:
            self._record(t_new, x_new)
        t, x = self.hub.get_timeseries(LIVE_SECONDS)
        self.live_plot.show_data(t - t[-1] if t.size else t, x * self._unit()[0])

        now = time.perf_counter()
        if t.size and t[-1] != self._newest:
            self._newest, self._newest_wall = t[-1], now
        self._turn_star(now)
        if now - self._last_readout_wall >= READOUT_INTERVAL_S:
            self._last_readout_wall = now
            self._label_y_axes()
            self._update_analysis_plots()
            self._update_readouts(silent=now - self._newest_wall > SILENCE_S)

    def _turn_star(self, now: float):
        """Turn the star so that its beam meets the viewer when a pulse arrives."""
        period, pulse = self.hub.period_s, self.hub.last_pulse_s()
        silent = now - self._newest_wall > SILENCE_S
        if period is None or pulse is None or silent:
            self.star.set_phase(None)
        else:
            time_s = self._newest + now - self._newest_wall
            self.star.set_phase((time_s - pulse) / period % 1.0)

    def _forget_best(self):
        self._best = None
        self.texts.clear(self.best_label)
        self.best_line.setVisible(False)

    def _update_analysis_plots(self):
        psd, fold, period = self.hub.get_psd(), self.hub.get_folded(), self.hub.period_s
        nothing = np.empty(0)
        factor = self._unit()[0]
        if psd is None:
            self.spectrum_plot.show_data(nothing, nothing)
        else:
            shown = psd.f_hz <= SPECTRUM_MAX_HZ
            self.spectrum_plot.show_data(psd.f_hz[shown], psd.pxx[shown] * factor**2)
        if fold is None:
            self.profile_plot.show_data(nothing, nothing)
        else:
            filled = fold.counts > 0
            self.profile_plot.show_data(fold.phase[filled], fold.profile[filled] * factor)
        self.spin_marker.setVisible(period is not None)
        if period is not None:
            self.spin_marker.setValue(1.0 / period)
        self.stack_plot.show_stack(self.hub.get_stack())
        if self.hub.spin_history:
            times, periods = np.array(self.hub.spin_history).T
            lost = np.flatnonzero(np.diff(times) > 2.0) + 1   # leave gaps where there was no pulsar
            self.history_plot.show_data(np.insert(times, lost, np.nan) - self._newest,
                                        np.insert(periods, lost, np.nan))
        else:
            self.history_plot.show_data(nothing, nothing)

    def _update_readouts(self, silent: bool):
        # Old readings are not shown as if they were current.
        period = None if silent else self.hub.period_s
        height = None if silent else self.hub.signal_strength()
        self.period_label.setText("–" if period is None else f"{period:.3f} s")
        if period is None:
            self.texts.clear(self.rate_label)
        else:
            self.texts.show(self.rate_label, "turns_per_second", rate=1.0 / period)
        self.scale.set_period(period)
        self._update_strength(height)
        self._update_quality(None if silent else self.hub.reach())
        self._update_light(None if silent else self.hub.level_v)

        level = self.hub.level_v
        if self._newest is None:
            message = "unreadable" if silent else "waiting"
        elif silent:
            message = "silent"
        elif level is not None and level < SWAMPED_V:
            message = "swamped"
        elif period is None and self.hub.has_steady_beam():
            message = "steady_beam"
        elif self.hub.get_psd() is None:
            message = "collecting"
        elif period is None:
            message = "not_found"
        else:
            message = "found"
        self.texts.show(self.status, message, port=self.port_box.currentData(), seconds=MIN_SPAN_S)

    def _update_strength(self, strength: Optional[float]):
        factor, unit = self._unit()

        def text(volts):
            return f"{volts * factor:.1f} {unit}" if factor > 1 else f"{volts:.2f} {unit}"

        self.height_label.setText("–" if strength is None else text(strength))
        low, high = METER_V
        share = np.log(max(strength or 0.0, low) / low) / np.log(high / low)
        self.height_bar.setValue(int(1000 * min(share, 1.0)))

        now = time.perf_counter()
        self._strengths.append((now, np.nan if strength is None else strength * factor))
        while self._strengths[0][0] < now - AIMING_SECONDS:
            self._strengths.popleft()
        if strength is not None and strength > (self._best or 0.0):
            self._best = strength
            self.texts.show(self.best_label, "best_so_far", strength=text(strength))
            self.best_line.setValue(strength * factor)
            self.best_line.setVisible(True)
        times, strengths = np.array(self._strengths).T
        self.strength_plot.show_data(times - now, strengths)

    def _update_quality(self, reach: Optional[float]):
        if reach is None:
            self.texts.clear(self.quality_label, "–")
            self.texts.show(self.quality_note, "no_detection")
            return
        self.texts.show(self.quality_label, "weak" if reach < 1.2 else "good" if reach < 2 else "strong")
        self.texts.show(self.quality_note, "nearly_lost" if reach < 1.2 else "reach", reach=reach)

    def _update_light(self, level: Optional[float]):
        if level is None:
            self.light_label.setText("–")
            self.texts.show(self.light_note, "light_unknown")
            return
        share = min(max((DARK_V - level) / (DARK_V - SWAMPED_V), 0.0), 1.0)
        self.light_label.setText(f"{100 * share:.0f}%")
        self.texts.show(self.light_note, "light_high" if share > 0.7 else "light_fine")

    def closeEvent(self, event):
        self._save_screen()
        self.stop()
        super().closeEvent(event)


def match_thai_font(app: QtWidgets.QApplication):
    """Draw Thai in the font that comes with BEAT, and everything else in the desktop's own."""
    for file in ("NotoSansThai-Regular.ttf", "NotoSansThai-Bold.ttf"):
        QtGui.QFontDatabase.addApplicationFont(str(RESOURCES / "fonts" / file))
    font = app.font()
    font.setFamilies([QtGui.QFontInfo(font).family(), "Noto Sans Thai"])
    app.setFont(font)


def computer_is_thai() -> bool:
    """Tell whether the computer's texts, or its dates and numbers, are in Thai."""
    system = QtCore.QLocale.system()
    return (system.language() == QtCore.QLocale.Language.Thai
            or "".join(system.uiLanguages()[:1]).split("-")[0] == "th")


def self_test(app: QtWidgets.QApplication, picture: str) -> int:
    """
    Check an installation: find the simulated pulsar and save a picture of the window.

    Returns
    -------
    int
        0 if everything worked, otherwise 1. The app then exits with this code.
    """
    window = BeatWindow()
    window.source_box.setCurrentIndex(window.source_box.findData(SIMULATED))
    window.screens.button(SHOW).click()
    window.show()
    window.start()
    deadline = time.perf_counter() + SELF_TEST_SECONDS

    def check():
        found = window.scale.isVisible() and window.period_label.text() == "0.500 s"
        if found or time.perf_counter() > deadline:
            saved = window.grab().save(picture)
            system = QtCore.QLocale.system()
            print(f"Pulsar {'found' if found else 'not found'}, language {window.texts.language}",
                  f"(computer: {system.name()}, {' '.join(system.uiLanguages())})")
            window.close()
            app.exit(0 if found and saved else 1)

    timer = QtCore.QTimer(interval=500)
    timer.timeout.connect(check)
    timer.start()
    return app.exec()


def main():
    """Command line entry point."""
    parser = argparse.ArgumentParser(prog="beat", description="BEAT pulsar demonstrator")
    parser.add_argument("--port", help="receiver's serial port, e.g. /dev/ttyUSB1 or COM3")
    if sys.platform == "linux" and not hasattr(sys, "frozen"):   # the installer does this itself
        parser.add_argument("--install-launcher", action="store_true",
                            help="add BEAT to the desktop's app menu and exit")
    parser.add_argument("--self-test", metavar="PICTURE",
                        help="find the simulated pulsar, save a picture of the window and exit")
    parser.add_argument("--version", action="version", version=f"BEAT {__version__}")
    args = parser.parse_args()
    if getattr(args, "install_launcher", False):
        print(f"Added BEAT to the app menu: {install_launcher()}")
        return

    signal.signal(signal.SIGINT, signal.SIG_DFL)   # let Ctrl+C in the terminal close the window
    if is_in_menu():
        # Ties the window to its menu entry. Qt reports an error if the entry is
        # missing, or if this is set after the application has started.
        QtGui.QGuiApplication.setDesktopFileName(APP_ID)
    app = QtWidgets.QApplication(sys.argv[:1])
    app.setOrganizationName("BEAT")
    app.setApplicationName("BEAT self-test" if args.self_test else "BEAT")   # own settings
    if not (sys.platform == "darwin" and hasattr(sys, "frozen")):   # there the app brings its own
        app.setWindowIcon(QtGui.QIcon(str(RESOURCES / "icon.svg")))
    match_thai_font(app)
    if args.self_test:
        sys.exit(self_test(app, args.self_test))
    window = BeatWindow(args.port)
    window.show()
    sys.exit(app.exec())
