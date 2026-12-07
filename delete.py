#!/usr/bin/env python3
"""Deletes specific files on a uniTFT display.

Examples:
  python3 delete.py jump.emc
  python3 delete.py tick.emc sec.emc -y
  python3 delete.py /Default/macro/Default.emc
"""
import argparse, sys
from flash import Display

PROTECTED = ("DV_InterfaceSettings",)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+", help="Path on the display, e.g. jump.emc")
    ap.add_argument("--port", default="/dev/ttyACM0")
    ap.add_argument("-y", "--yes", action="store_true", help="No confirmation")
    a = ap.parse_args()

    targets = [f.strip().lstrip("/") for f in a.files]
    for t in targets:
        if not t or t.endswith("/"):
            sys.exit(f"Ungueltiger Dateiname: {t!r}")
        if any(t.startswith(p) for p in PROTECTED):
            sys.exit(f"Geschuetzt (Werksprojekt): {t}")

    print("Zu loeschen:")
    for t in targets:
        print(f"  </{t}>")
    if not a.yes and input("Wirklich loeschen? [j/N] ").strip().lower() != "j":
        sys.exit("Abgebrochen")

    d = Display(a.port)
    try:
        d.ctrl(b"C\xff")
        d.ctrl(b"G\x01")
        d.drain(1.0)
        for t in targets:
            d.delete_file(t)
            print(f"geloescht </{t}>")
        d.ctrl(b"G\x00")
    finally:
        try:
            d.s.reset_input_buffer()
            d.ctrl(b"G\x00")
        except Exception:
            pass
        d.s.close()

if __name__ == "__main__":
    main()