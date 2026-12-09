# cat.py
import sys, time
from flash import Display

d = Display("/dev/ttyACM0")

def read_file(d, remote):
    d.cmd(f"#FRO <{remote}>\n".encode())
    d.cmd(b"#FRD\n")
    time.sleep(0.3)
    raw = d.sendbuffer()
    d.cmd(b"#FRC\n")
    i = raw.find(b"\x1bFRD")
    if i >= 0:
        n = int.from_bytes(raw[i + 4:i + 8], "little")
        return raw[i + 8:i + 8 + n]
    return raw

files = sys.argv[1:]

try:
    d.ctrl(b"C\xff"); d.ctrl(b"G\x01"); d.drain(1.0)
    for f in files:
        print(f"===== {f} =====")
        print(read_file(d, f).decode("latin-1"))
finally:
    try:
        d.s.reset_input_buffer(); d.ctrl(b"G\x00")
    except Exception:
        pass
    d.s.close()