"""
Every text in the BEAT window, in English and Thai.

To correct a text, change it here. The parts in {braces} are filled in by the app
and must stay as they are.
"""

LANGUAGES = (("en", "English"), ("th", "ไทย"))

TEXTS = {   # name: (English, Thai)
    # ---- both screens ----
    "show": ("Show", "จัดแสดง"),
    "setup": ("Setup", "ตั้งค่า"),
    "spin_period": ("Spin period", "คาบการหมุน"),
    "turns_per_second": ("{rate:.2f} turns per second", "{rate:.2f} รอบต่อวินาที"),
    "start": ("Start", "เริ่ม"),
    "stop": ("Stop", "หยุด"),
    "live_title": ("Live signal", "สัญญาณ"),
    "time_axis": ("Time before now (s)", "เวลาก่อนปัจจุบัน (วินาที)"),
    "signal_axis": ("Signal ({unit})", "สัญญาณ ({unit})"),

    # ---- Show ----
    "spectrum_title": ("Power spectrum", "สเปกตรัมกำลัง"),
    "frequency_axis": ("Frequency (Hz)", "ความถี่ (Hz)"),
    "power_axis": ("Power ({unit}²)", "กำลัง ({unit}²)"),
    "spin_marker": ("spin {value:.3f} Hz", "การหมุน {value:.3f} Hz"),
    "profile_title": ("Pulse profile", "ลักษณะพัลส์"),
    "phase_axis": ("Phase (turns)", "เฟส (รอบ)"),
    "mean_signal_axis": ("Mean signal ({unit})", "สัญญาณเฉลี่ย ({unit})"),
    "stack_title": ("Pulse stack", "กราฟเรียงซ้อนของสัญญาณพัลส์"),
    "stack_axis": ("Turns, newest at the top", "รอบการหมุน (ล่าสุดอยู่บนสุด)"),
    "history_title": ("Spin period over time", "คาบการหมุนตามเวลา"),
    "period_axis": ("Period (s)", "คาบ (วินาที)"),
    "scale_title": ("Your pulsar among real ones", "พัลซาร์ของคุณเทียบกับพัลซาร์จริง"),
    "yours": ("Yours: {period:.2f} s", "ของคุณ: {period:.2f} s"),
    "fastest_known": ("Fastest known (J1748−2446ad)", "เร็วที่สุดที่เคยพบ (J1748−2446ad)"),
    "first_discovered": ("First discovered (B1919+21)", "ดวงแรกที่ค้นพบ (B1919+21)"),
    "slowest_known": ("Slowest known (J0901−4046)", "ช้าที่สุดที่เคยพบ (J0901−4046)"),

    # ---- Setup ----
    "strength": ("Signal strength", "ความแรงสัญญาณ"),
    "best_so_far": ("Best so far: {strength}", "สูงสุด: {strength}"),
    "reset_best": ("Reset best", "รีเซ็ตค่าสูงสุด"),
    "strength_title": ("Signal strength over the last minute", "ความแรงสัญญาณในหนึ่งนาทีที่ผ่านมา"),
    "strength_axis": ("Strength ({unit})", "ความแรง ({unit})"),
    "best_marker": ("best", "สูงสุด"),
    "detection": ("Detection", "การตรวจจับ"),
    "weak": ("Weak", "อ่อน"),
    "good": ("Good", "ดี"),
    "strong": ("Strong", "ดีมาก"),
    "no_detection": ("Shows how safely the pulsar is found.", "บอกว่าตรวจจับพัลซาร์ได้มั่นคงแค่ไหน"),
    "nearly_lost": ("Close to being lost. Improve the aim or move closer.",
                    "สัญญาณเกือบหลุดแล้ว ลองเล็งใหม่หรือขยับเข้าใกล้"),
    "reach": ("With this aim, it should still be found {reach:.1f} times as far away.",
              "ถ้าเล็งแบบนี้ น่าจะยังตรวจจับได้เมื่อระยะเพิ่มเป็น {reach:.1f} เท่า"),
    "room_light": ("Room light", "แสงในห้อง"),
    "light_fine": ("of what the receiver can take. That is fine.",
                   "ของแสงที่ตัวรับทนได้ อยู่ในเกณฑ์ปกติ"),
    "light_high": ("of what the receiver can take. Shade it from the lamps.",
                   "ของแสงที่ตัวรับทนได้ ควรบังแสงจากหลอดไฟ"),
    "light_unknown": ("Only the ir_receiver sketch measures this.",
                      "วัดได้เฉพาะเมื่อตัวรับใช้โปรแกรม ir_receiver"),
    "recording": ("Recording", "การบันทึก"),
    "record": ("Record", "บันทึก"),
    "stop_recording": ("Stop recording", "หยุดบันทึก"),
    "record_hint": ("Saves the readings to a file.", "บันทึกค่าที่วัดได้ลงไฟล์"),
    "record_progress": ("Recording, {seconds:.0f} s so far.", "กำลังบันทึก ผ่านไป {seconds:.0f} วินาที"),
    "record_saved": ("Saved {seconds:.0f} s as {name} in {folder}.",
                     "บันทึกแล้ว {seconds:.0f} วินาที เป็นไฟล์ {name} ใน {folder}"),
    "record_no_file": ("Could not save to {folder}: {reason}.", "บันทึกลงใน {folder} ไม่ได้: {reason}"),
    "record_stopped": ("Recording stopped: {reason}.", "การบันทึกหยุดลง: {reason}"),
    "text_size": ("Text size", "ขนาดตัวอักษร"),
    "line_width": ("Line thickness", "ความหนาของเส้น"),
    "source": ("Source", "แหล่งสัญญาณ"),
    "simulated": ("Nice Pulsar (simulated)", "Nice Pulsar (สัญญาณจำลอง)"),
    "esp32": ("Model Pulsar (ESP32)", "Model Pulsar (ESP32)"),
    "port": ("Receiver port", "พอร์ตของตัวรับ"),
    "no_port": ("No USB port found", "ไม่พบพอร์ต USB"),

    # ---- messages below the Start button ----
    "press_start": ("Press Start to begin.", "กด “เริ่ม” เพื่อเริ่มใช้งาน"),
    "stopped": ("Stopped.", "หยุดแล้ว"),
    "plug_in": ("No USB serial port found. Plug in the receiver and press Start.",
                "ไม่พบพอร์ต USB เสียบสายของตัวรับ แล้วกด “เริ่ม”"),
    "no_permission": ("No permission to use {port}. Run: sudo usermod -aG dialout $USER, "
                      "then log out and back in.",
                      "ไม่มีสิทธิ์ใช้ {port} ให้รันคำสั่ง sudo usermod -aG dialout $USER "
                      "แล้วออกจากระบบและเข้าใหม่"),
    "port_in_use": ("{port} is in use by another program. Close it and press Start.",
                    "โปรแกรมอื่นกำลังใช้ {port} อยู่ ปิดโปรแกรมนั้น แล้วกด “เริ่ม”"),
    "cannot_open": ("Could not open {port}. Check the cable and press Start.",
                    "เปิด {port} ไม่ได้ ตรวจดูสาย แล้วกด “เริ่ม”"),
    "disconnected": ("Lost the connection to the receiver. Check the cable and press Start.",
                     "การเชื่อมต่อกับตัวรับหลุด ตรวจดูสาย แล้วกด “เริ่ม”"),
    "waiting": ("Waiting for the receiver…", "กำลังรอตัวรับ…"),
    "unreadable": ("Nothing readable from {port}. Check that this port is the receiver, not the emitter.",
                   "อ่านข้อมูลจาก {port} ไม่ได้ ตรวจดูว่าพอร์ตนี้เป็นของตัวรับ ไม่ใช่ตัวส่ง"),
    "silent": ("The receiver stopped sending. Press its reset (EN) button.",
               "ตัวรับหยุดส่งข้อมูล กดปุ่มรีเซ็ต (EN) บนตัวรับ"),
    "swamped": ("Too much light on the receiver. Shade it from the lamps or turn it away from them.",
                "แสงเข้าตัวรับมากเกินไป บังแสงจากหลอดไฟ หรือหันตัวรับไปทางอื่น"),
    "steady_beam": ("Steady beam found. Aim for the greatest signal strength, then spin the pulsar.",
                    "พบลำแสงคงที่แล้ว เล็งให้ความแรงสัญญาณสูงที่สุด แล้วหมุนพัลซาร์"),
    "collecting": ("Collecting signal. The first result takes {seconds:.0f} seconds.",
                   "กำลังเก็บสัญญาณ รอผลแรกประมาณ {seconds:.0f} วินาที"),
    "not_found": ("No steady pulse found. Check the aim, the distance and that the pulsar is spinning.",
                  "ยังไม่พบพัลส์ที่สม่ำเสมอ ตรวจดูการเล็ง ระยะห่าง และดูว่าพัลซาร์กำลังหมุนอยู่"),
    "found": ("Pulsar found.", "พบพัลซาร์แล้ว"),
}


class Texts:
    """Shows texts in the chosen language and changes them all when it is switched."""

    def __init__(self):
        self.language = LANGUAGES[0][0]
        self._shown = {}   # where: (name, values)

    def get(self, name: str, /, **values) -> str:
        """Return a text. Without values, any {braces} in it are left as they are."""
        text = TEXTS[name][[code for code, _ in LANGUAGES].index(self.language)]
        return text.format(**values) if values else text

    def show(self, where, name: str, /, **values):
        """
        Show a text and remember it, so that it follows the language.

        Parameters
        ----------
        where : widget or function
            A widget with a setText method, or a function that takes the text.
        name : str
            Name in `TEXTS`.
        **values
            What to fill in.
        """
        self._shown[where] = (name, values)
        getattr(where, "setText", where)(self.get(name, **values))

    def clear(self, widget, text: str = " "):
        """Show nothing, or a text that is the same in every language."""
        self._shown.pop(widget, None)
        widget.setText(text)

    def set_language(self, language: str):
        """Switch every text shown so far to 'en' or 'th'."""
        self.language = language
        for where, (name, values) in self._shown.items():
            getattr(where, "setText", where)(self.get(name, **values))
