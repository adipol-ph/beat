"""Plots and other display parts of the BEAT window."""

from typing import Optional

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets
from serial.tools import list_ports

from beat.desktop.texts import TEXTS, Texts
from beat.signal.signal import StackResult

SURFACE, PANEL, GRID = "#191919", "#222222", "#4a4a4a"
TEXT, TEXT_MUTED, SIGNAL = "#efefef", "#9c9c9c", "#338ced"

# Real pulsars and their spin periods in seconds, in order of period. The first
# entry is a name, or the name of a text in texts.py. The fastest and the slowest are those
# of the ATNF Pulsar Catalogue 2.9.0: https://www.atnf.csiro.au/research/pulsar/psrcat/
REAL_PULSARS = (
    ("fastest_known", 0.0014),
    ("Crab", 0.033),
    ("Vela", 0.089),
    ("Geminga", 0.237),
    ("B0329+54", 0.715),
    ("first_discovered", 1.337),
    ("slowest_known", 75.9),
)
# If there is no room for all the names, the first ones in this list are shown.
NAMES_FIRST = ("fastest_known", "first_discovered", "slowest_known", "Crab", "Vela", "B0329+54", "Geminga")


def sized_font(pixels: float) -> QtGui.QFont:
    font = QtWidgets.QApplication.font()
    font.setPixelSize(max(round(pixels), 1))
    return font


def line_pen(color: str, width: float) -> QtGui.QPen:
    pen = pg.mkPen(color, width=width)
    pen.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(QtCore.Qt.PenJoinStyle.RoundJoin)
    return pen


class NoisyLine(pg.PlotCurveItem):
    """
    Line that is drawn in short pieces. It must not contain NaN.

    Drawn in one go, 500 noisy points take Qt 40 ms if the line is wider than 1 pixel,
    as it is on a 4K screen. In pieces, they take 5 ms.
    """

    PIECE = 20   # points

    def paint(self, painter, option, widget):
        if self.xData is None or len(self.xData) < 2:
            return
        painter.setRenderHint(painter.RenderHint.Antialiasing)
        painter.setPen(self.opts["pen"])
        for start in range(0, len(self.xData) - 1, self.PIECE):
            piece = slice(start, start + self.PIECE + 1)
            painter.drawPolyline(pg.functions.arrayToQPolygonF(self.xData[piece], self.yData[piece]))


class EndLabelAxis(pg.AxisItem):
    """Axis with room for the labels at both ends, which pyqtgraph drops when the grid is on."""

    room = 15.0   # pixels on either side

    def boundingRect(self):
        return super().boundingRect().adjusted(-self.room, 0, self.room, 0)


class BasePlot(pg.PlotWidget):
    """Empty plot in the style of the window, with fixed x limits."""

    LEFT_WIDTH: Optional[float] = None   # width of the left axis; None fits it to its labels

    def __init__(self, x_range: tuple):
        super().__init__(background=SURFACE, axisItems={"bottom": EndLabelAxis("bottom")})
        self._title = ""
        self._zoom = 1.0
        for side in ("bottom", "left"):
            axis = self.getAxis(side)
            axis.setTextPen(TEXT_MUTED)
            axis.enableAutoSIPrefix(False)
        self.setMinimumSize(0, 0)
        self.showGrid(x=True, y=True, alpha=0.25)
        # Locked, so visitors cannot drag the plot out of view.
        self.setMouseEnabled(x=False, y=False)
        self.setMenuEnabled(False)
        self.hideButtons()
        self.setXRange(*x_range, padding=0)

    def set_title(self, text: str):
        self._title = text
        item, height = self.getPlotItem(), 30 * self._zoom
        item.setTitle(text, color=TEXT, size=f"{16 * self._zoom:.0f}px")
        item.titleLabel.setMaximumHeight(height)   # pyqtgraph always makes room for 30 pixels
        item.layout.setRowFixedHeight(0, height)
        # A title that is wider than its plot would push the plot out of view.
        width = QtGui.QFontMetricsF(sized_font(16 * self._zoom)).horizontalAdvance(text)
        self.setMinimumWidth(round(width + ((self.LEFT_WIDTH or 30) + 20) * self._zoom))

    def set_x_label(self, text: str):
        self._set_label("bottom", text)

    def set_y_label(self, text: str):
        if self.getAxis("left").labelText != text:
            self._set_label("left", text)

    def _set_label(self, side: str, text: str):
        self.setLabel(side, text, **{"color": TEXT_MUTED, "font-size": f"{13 * self._zoom:.0f}px"})

    def set_look(self, zoom: float, line_width: float):
        """
        Set the sizes for the screen.

        Parameters
        ----------
        zoom : float
            Size of the text and spacing, 1 for a window of 1200 x 760 pixels.
        line_width : float
            Factor for the width of the plotted lines.
        """
        self._zoom = zoom
        self.setMinimumHeight(round(145 * zoom))
        self.getPlotItem().layout.setContentsMargins(0, 0, 14 * zoom, 0)
        self.set_title(self._title)
        for side in ("bottom", "left"):
            axis = self.getAxis(side)
            axis.setPen(pg.mkPen(GRID, width=max(zoom, 1)))
            axis.setStyle(tickFont=sized_font(12 * zoom), tickTextOffset=round(4 * zoom))
            self._set_label(side, axis.labelText)
        self.getAxis("bottom").room = 15 * zoom
        self.getAxis("bottom").setHeight(46 * zoom)
        if self.LEFT_WIDTH:
            self.getAxis("left").setWidth(self.LEFT_WIDTH * zoom)


class Plot(BasePlot):
    """
    One line, with a y range that follows the data calmly.

    Parameters
    ----------
    x_range : tuple
        Fixed limits of the x axis.
    line_width : float, optional
        Width of the line in pixels, before any scaling (default: 2).
    noisy : bool, optional
        Whether to draw it as a `NoisyLine` (default: False).
    min_share : float, optional
        Smallest y range, as a share of the values, so that a nearly constant line
        looks constant (default: 0).
    """

    LEFT_WIDTH = 64   # keeps the plot still when tick labels change

    def __init__(self, x_range: tuple, line_width: float = 2, noisy: bool = False,
                 min_share: float = 0.0):
        super().__init__(x_range)
        self.line = NoisyLine() if noisy else pg.PlotDataItem(antialias=True, connect="finite")
        self.addItem(self.line)
        self._line_width = line_width
        self._min_share = min_share
        self._y_range = None

    def set_look(self, zoom: float, line_width: float):
        super().set_look(zoom, line_width)
        self.line.setPen(line_pen(SIGNAL, self._line_width * line_width * zoom))

    def show_data(self, x: np.ndarray, y: np.ndarray):
        """Draw the line, rescaling only when it leaves the view or gets small in it."""
        self.line.setData(x, y)
        if not np.isfinite(y).any():
            self._y_range = None
            return
        low, high = float(np.nanmin(y)), float(np.nanmax(y))
        middle = 0.5 * (low + high)
        span = max(high - low, self._min_share * abs(middle), 1e-9)
        if self._y_range is not None:
            bottom, top = self._y_range
            if low >= bottom and high <= top and span > 0.5 * (top - bottom):
                return
        self._y_range = (middle - 0.6 * span, middle + 0.65 * span)
        self.setYRange(*self._y_range, padding=0)


class PulseStack(BasePlot):
    """The latest turns drawn one above the other, newest at the top."""

    PULSE_ROWS = 4.0   # height of a typical pulse, in rows

    def __init__(self, turns: int):
        super().__init__((0, 1))
        self.getAxis("left").setStyle(showValues=False, tickLength=0)
        self.showGrid(x=True, y=False, alpha=0.25)
        self.setYRange(-1, turns + self.PULSE_ROWS, padding=0)
        self._curves = []
        for row in range(turns):
            # Filled down to its base line, so that each turn hides those behind it.
            curve = pg.PlotCurveItem(antialias=True, fillLevel=row - 0.5, brush=SURFACE)
            curve.setZValue(-row)
            self.addItem(curve)
            self._curves.append(curve)
        self._pens = ()

    def set_look(self, zoom: float, line_width: float):
        super().set_look(zoom, line_width)
        self._pens = (line_pen(TEXT, line_width * zoom), line_pen(SIGNAL, 2 * line_width * zoom))
        shown = [curve for curve in self._curves if curve.isVisible()]
        for curve in shown:
            curve.setPen(self._pens[curve is shown[-1]])

    def show_stack(self, stack: Optional[StackResult]):
        rows = np.empty((0, 0)) if stack is None else stack.rows
        if len(rows):
            base = np.median(rows)
            height = max(np.median(rows.max(axis=1)) - base, 1e-9)
            rows = (rows - base) / height * self.PULSE_ROWS
        for index, curve in enumerate(self._curves):
            if index < len(rows):
                curve.setPen(self._pens[index == len(rows) - 1])   # the newest stands out
                curve.setData(stack.phase, rows[index] + index)
            curve.setVisible(index < len(rows))


class StarView(QtWidgets.QWidget):
    """
    A pulsar seen from Earth: a star with two beams, turning in step with the signal.

    The upper beam points straight at the viewer at phase 0, when the pulse arrives.
    """

    TILT = np.radians(60)         # between the spin axis and the beams
    BEAM_SPREAD = np.tan(np.radians(11))

    def __init__(self):
        super().__init__()
        self._phase: Optional[float] = None
        self._zoom = 1.0

    def set_zoom(self, zoom: float):
        self._zoom = zoom
        self.setMinimumSize(round(150 * zoom), round(150 * zoom))
        self.setMaximumHeight(round(250 * zoom))

    def set_phase(self, phase: Optional[float]):
        """Turn the star to `phase` (in turns), or hide the beams if None."""
        if phase != self._phase:
            self._phase = phase
            self.update()

    def beam_direction(self) -> np.ndarray:
        """Return the upper beam's direction: right, up, towards the viewer."""
        turn = 2 * np.pi * self._phase
        x = np.sin(self.TILT) * np.sin(turn)
        y, z = np.cos(self.TILT), np.sin(self.TILT) * np.cos(turn)
        lean = np.pi / 2 - self.TILT   # tips the star forward until the beam meets the viewer
        return np.array([x, y * np.cos(lean) - z * np.sin(lean),
                         y * np.sin(lean) + z * np.cos(lean)])

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.translate(self.width() / 2, self.height() / 2)
        size = min(self.width(), self.height())
        radius, length = 0.15 * size, 0.52 * size

        lean = np.pi / 2 - self.TILT
        axis = 0.42 * size * np.cos(lean)
        painter.setPen(QtGui.QPen(QtGui.QColor(TEXT_MUTED), max(self._zoom, 1),
                                  QtCore.Qt.PenStyle.DashLine))
        painter.drawLine(QtCore.QPointF(0, -axis), QtCore.QPointF(0, axis))
        if self._phase is None:
            self._draw_star(painter, radius, 0.0)
            return
        beam = self.beam_direction()
        towards, away = (beam, -beam) if beam[2] > 0 else (-beam, beam)
        flash = max(beam[2], 0.0) ** 24
        self._draw_beam(painter, away, length, 0.6)
        self._draw_star(painter, radius, flash)
        self._draw_beam(painter, towards, length, 1 - flash)   # the flash takes over from the beam

    def _draw_star(self, painter, radius: float, flash: float):
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        ball = QtGui.QRadialGradient(-0.35 * radius, -0.35 * radius, 1.5 * radius)
        ball.setColorAt(0, QtGui.QColor("#ffffff"))
        ball.setColorAt(1, QtGui.QColor("#5b7fa8"))
        painter.setBrush(ball)
        painter.drawEllipse(QtCore.QPointF(0, 0), radius, radius)
        if flash > 0.01:   # the beam shines into our eyes
            glow = QtGui.QRadialGradient(0, 0, 3.2 * radius)
            glow.setColorAt(0, QtGui.QColor(255, 255, 255, int(255 * flash)))
            glow.setColorAt(0.3, QtGui.QColor(190, 225, 255, int(210 * flash)))
            glow.setColorAt(1, QtGui.QColor(51, 140, 237, 0))
            painter.setBrush(glow)
            painter.drawEllipse(QtCore.QPointF(0, 0), 3.2 * radius, 3.2 * radius)

    def _draw_beam(self, painter, direction: np.ndarray, length: float, strength: float):
        """Draw a cone of light from the centre, as it looks from the viewer's side."""
        right, up, near = direction
        flat = float(np.hypot(right, up))
        spread = self.BEAM_SPREAD * length
        cone = QtGui.QPainterPath()
        cone.addEllipse(QtCore.QPointF(flat * length, 0), spread * abs(near), spread)
        if flat > 0.05:
            sides = QtGui.QPainterPath()
            sides.addPolygon(QtGui.QPolygonF([QtCore.QPointF(0, 0),
                                              QtCore.QPointF(flat * length, spread),
                                              QtCore.QPointF(flat * length, -spread)]))
            sides.closeSubpath()
            cone = cone.united(sides)
        light = QtGui.QRadialGradient(0, 0, max(flat * length, spread) * 1.05)
        light.setColorAt(0, QtGui.QColor(200, 230, 255, int(240 * strength)))
        light.setColorAt(0.5, QtGui.QColor(110, 180, 250, int(170 * strength)))
        light.setColorAt(1, QtGui.QColor(51, 140, 237, 0))
        painter.save()
        painter.rotate(np.degrees(np.arctan2(-up, right)))
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(light)
        painter.drawPath(cone)
        painter.restore()


class PulsarScale(QtWidgets.QWidget):
    """The measured spin period on a line with those of real pulsars."""

    SHORTEST_S, LONGEST_S = 0.001, 100.0
    TICKS = ((0.001, "1 ms"), (0.01, "10 ms"), (0.1, "0.1 s"), (1.0, "1 s"), (10.0, "10 s"),
             (100.0, "100 s"))
    MARGIN, HEIGHT, MIN_WIDTH = 48, 172, 400   # in pixels before scaling, like all sizes in paintEvent

    def __init__(self, texts: Texts):
        super().__init__()
        self._zoom = 1.0
        self._texts = texts
        self._title = ""
        self._period: Optional[float] = None

    def set_title(self, text: str):
        self._title = text
        self.update()

    def set_zoom(self, zoom: float):
        self._zoom = zoom
        self.setMinimumSize(round(self.MIN_WIDTH * zoom), round(self.HEIGHT * zoom))
        self.update()

    def set_period(self, period: Optional[float]):
        if period != self._period:
            self._period = period
            self.update()

    def position(self, period: float) -> float:
        """Return the x position of a period on the (logarithmic) line."""
        share = np.log(period / self.SHORTEST_S) / np.log(self.LONGEST_S / self.SHORTEST_S)
        return self.MARGIN + share * (self.width() / self._zoom - 2 * self.MARGIN)

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.scale(self._zoom, self._zoom)
        full_width, full_height = self.width() / self._zoom, self.height() / self._zoom
        # Thai puts marks above and below the letters, outside the usual line height.
        centred = QtCore.Qt.AlignmentFlag.AlignCenter | QtCore.Qt.TextFlag.TextDontClip
        font = painter.font()

        def write(x, y, text, color, size, bold=False):
            """Write one line centred on x, kept inside the widget, hiding what is behind it."""
            font.setPixelSize(size)
            font.setBold(bold)
            painter.setFont(font)
            painter.setPen(QtGui.QColor(color))
            width = painter.fontMetrics().horizontalAdvance(text) + 4
            left = min(max(x - width / 2, 0), full_width - width)
            box = QtCore.QRectF(left, y, width, size + 4)
            painter.fillRect(box, QtGui.QColor(SURFACE))
            painter.drawText(box, centred, text)

        write(full_width / 2, 4, self._title, TEXT, 16)
        line = 100 + int(0.4 * max(full_height - self.HEIGHT, 0))
        yours = None
        if self._period is not None:
            yours = self.position(min(max(self._period, self.SHORTEST_S), self.LONGEST_S))
            painter.setPen(QtGui.QPen(QtGui.QColor(SIGNAL), 2))
            painter.drawLine(QtCore.QPointF(yours, line - 54), QtCore.QPointF(yours, line))
        painter.setPen(QtGui.QPen(QtGui.QColor(GRID), 2))
        painter.drawLine(QtCore.QPointF(self.MARGIN, line),
                         QtCore.QPointF(full_width - self.MARGIN, line))
        for period, text in self.TICKS:
            x = self.position(period)
            painter.setPen(QtGui.QPen(QtGui.QColor(GRID), 2))
            painter.drawLine(QtCore.QPointF(x, line - 4), QtCore.QPointF(x, line + 4))
            write(x, line + 6, text, TEXT_MUTED, 11)

        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(QtGui.QColor(TEXT))
        for _, period in REAL_PULSARS:
            painter.drawEllipse(QtCore.QPointF(self.position(period), line), 4, 4)
        for x, name_x, above, name, period in self.names_that_fit(painter):
            top = line - 44 if above else line + 26
            write(x, top + 17, period, TEXT_MUTED, 12)
            write(name_x, top, name, TEXT, 12)

        if yours is not None:
            painter.setBrush(QtGui.QColor(SIGNAL))
            painter.setPen(QtGui.QPen(QtGui.QColor(SURFACE), 2))
            painter.drawEllipse(QtCore.QPointF(yours, line), 8, 8)
            write(yours, line - 73, self._texts.get("yours", period=self._period), TEXT, 14, bold=True)

    def names_that_fit(self, painter: QtGui.QPainter) -> list:
        """
        Return the names with enough room, as tuples of the x position of the pulsar and of
        the middle of its name, whether it goes above the line, its name and its period.
        """
        font = painter.font()
        font.setPixelSize(12)
        font.setBold(False)
        metrics = QtGui.QFontMetricsF(font)
        rows, names = {True: {}, False: {}}, []
        for name in NAMES_FIRST:
            index = [n for n, _ in REAL_PULSARS].index(name)
            period = REAL_PULSARS[index][1]
            above = index % 2 == 0   # above and below in turn
            text = self._texts.get(name) if name in TEXTS else name
            row = {**rows[above], (self.position(period), text, period): metrics.horizontalAdvance(text) + 16}
            if self._line_up(row) is not None:
                rows[above] = row
        for above, row in rows.items():
            for (x, text, period), middle in self._line_up(row).items():
                names.append((x, middle, above, text,
                              f"{period * 1000:.3g} ms" if period < 0.1 else f"{period:.3g} s"))
        return names

    def _line_up(self, row: dict) -> Optional[dict]:
        """
        Place names side by side, each centred on its pulsar or moved aside just enough.

        Parameters
        ----------
        row : dict
            Width of each name. The keys start with the x position of the pulsar.

        Returns
        -------
        dict or None
            Middle of each name, or None if one would not be at its pulsar any more.
        """
        full_width, end, middles = self.width() / self._zoom, 0.0, {}
        for key, width in sorted(row.items()):
            x = key[0]
            left = max(min(x - width / 2, full_width - width), end)
            end = left + width
            if not left <= x <= end or end > full_width + 0.1:   # 0.1 for rounding
                return None
            middles[key] = left + width / 2
        return middles


class Stepper(QtWidgets.QWidget):
    """
    A percentage with buttons to lower and raise it. Clicking the number returns to 100 %.

    Parameters
    ----------
    choices : tuple of int
        Percentages to step through, in rising order, with 100 among them.
    """

    changed = QtCore.Signal(int)

    def __init__(self, choices: tuple):
        super().__init__(objectName="block")
        self.choices = choices
        self.value = 100
        self._limit: Optional[float] = None
        self.less = QtWidgets.QPushButton("−", objectName="step", autoRepeat=True)
        self.number = QtWidgets.QPushButton(objectName="number")
        self.more = QtWidgets.QPushButton("+", objectName="step", autoRepeat=True)
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        row.addWidget(self.less)
        row.addWidget(self.number, 1)
        row.addWidget(self.more)
        self.less.clicked.connect(lambda: self.step(-1))
        self.more.clicked.connect(lambda: self.step(1))
        self.number.clicked.connect(self.reset)
        self._show()

    def set_value(self, value: int):
        """Choose a percentage. Anything that is not in the choices is ignored."""
        if value in self.choices and value != self.value:
            self.value = value
            self._show()
            self.changed.emit(value)

    def set_limit(self, limit: Optional[float]):
        """Show the percentage in use if it is lower than chosen, for lack of room."""
        self._limit = limit
        self._show()

    def step(self, direction: int):
        if direction > 0:
            values = [c for c in self.choices if c > self.value and self._limit is None]
        else:
            values = [c for c in self.choices if c < (self._limit or self.value)][::-1]
        if values:
            self.set_value(values[0])

    def reset(self):
        self.set_value(100)

    def _show(self):
        self.number.setText(f"{self._limit or self.value:.0f}%")
        self.less.setEnabled(self.value > self.choices[0])
        self.more.setEnabled(self.value < self.choices[-1] and self._limit is None)


class PortPicker(QtWidgets.QComboBox):
    """List of USB serial ports, refreshed every time it is opened."""

    def __init__(self, extra_port: Optional[str] = None):
        super().__init__()
        self._extra_port = extra_port   # given on the command line, may not be a USB port
        self.setSizeAdjustPolicy(self.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.refresh()

    def refresh(self, prefer: Optional[str] = None):
        """Look for ports again, keeping the selection (or `prefer`) if it is still there."""
        wanted = prefer or self.currentData()
        ports = {}
        for port in sorted(list_ports.comports()):
            if port.vid is not None:
                # Windows gives no product, and repeats the port in the description.
                name = port.product or port.description.replace(f" ({port.device})", "")
                ports[port.device] = f"{port.device.removeprefix('/dev/')}  ({name})"
        if self._extra_port:
            ports.setdefault(self._extra_port, self._extra_port)
        self.blockSignals(True)
        self.clear()
        for device, text in ports.items():
            self.addItem(text, device)
        self.setCurrentIndex(max(self.findData(wanted), 0) if ports else -1)
        self.blockSignals(False)

    def showPopup(self):
        before = self.currentData()
        self.refresh()
        if self.currentData() != before:
            self.currentIndexChanged.emit(self.currentIndex())
        super().showPopup()
