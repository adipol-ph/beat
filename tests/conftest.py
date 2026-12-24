import os
import sys

import pytest

if sys.platform != "win32":
    import pty
    import tty

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":   # the invisible screen does not find Windows' fonts by itself
    os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ["SystemRoot"], "Fonts"))


class FakeESP32:
    """A pseudo-terminal that behaves like the ESP32's USB serial port."""

    def __init__(self):
        self._master, self._slave = pty.openpty()
        tty.setraw(self._slave)
        self.port = os.ttyname(self._slave)

    def send(self, data: bytes):
        os.write(self._master, data)

    def unplug(self):
        for end in (self._master, self._slave):
            if end is not None:
                os.close(end)
        self._master = self._slave = None


@pytest.fixture
def esp32():
    if sys.platform == "win32":
        pytest.skip("Windows has no pseudo-terminals to stand in for the USB port")
    device = FakeESP32()
    yield device
    device.unplug()
