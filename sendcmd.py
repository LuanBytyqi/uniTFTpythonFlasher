#!/usr/bin/env python3
# sendcmd.py "<befehl>" ...
import sys
from flash import Display

d = Display("/dev/ttyACM0")
try:
    d.ctrl(b"C\xff"); d.ctrl(b"G\x01"); d.drain(1.0)
    for c in sys.argv[1:]:
        d.cmd((c + "\n").encode())
        print("ok:", c)
    d.ctrl(b"G\x00")
finally:
    d.s.close()