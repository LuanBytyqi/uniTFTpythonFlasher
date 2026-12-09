#!/usr/bin/env python3
# hexcat.py <pfad> ...
import sys, time
from flash import Display

d = Display("/dev/ttyACM0")
try:
    d.ctrl(b"C\xff"); d.ctrl(b"G\x01"); d.drain(1.0)
    for f in sys.argv[1:]:
        data = d.read_file(f)
        i = data.find(b"\x1bFRD")
        if i >= 0:
            n = int.from_bytes(data[i + 4:i + 8], "little")
            data = data[i + 8:i + 8 + n]
        print(f, len(data))
        print("  repr:", repr(data))
        print("  hex :", data.hex(" "))
    d.ctrl(b"G\x00")
finally:
    d.s.close()