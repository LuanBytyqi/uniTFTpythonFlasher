#!/usr/bin/env python3
from flash import Display

d = Display("/dev/ttyACM0")
try:
    d.ctrl(b"C\xff"); d.ctrl(b"G\x01"); d.drain(1.0)
    d.cmd(b"#XIV\n")
    import time; time.sleep(0.3)
    print(d.sendbuffer())
    d.cmd(b"#XIS\n")
    time.sleep(0.3)
    print(d.sendbuffer())
    d.ctrl(b"G\x00")
finally:
    d.s.close()