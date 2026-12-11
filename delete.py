#!/usr/bin/env python3
"""Deletes files on a uniTFT display.

Examples:
  python3 delete.py jump.emc
  python3 delete.py tick.emc sec.emc -y
  python3 delete.py --clean-root --dry-run
  python3 delete.py --clean-root
"""
import argparse, struct, sys, time
from flash import Display

PROTECTED = {"animation", "bin", "default", "dv_interfacesettings"}


def is_protected(path: str) -> bool:
    first = path.strip("/").split("/", 1)[0].lower()
    return first in PROTECTED


def list_dir(d, path="/"):
    d.cmd(f"#FDR <{path}>\n".encode())
    time.sleep(0.3)
    raw = b""
    while True:
        part = d.sendbuffer()
        if not part:
            break
        raw += part
    i = raw.find(b"\x1bFDR")
    if i < 0:
        return []
    p, out = i + 4, []
    while p < len(raw):
        e = raw.find(b"\x00", p)
        if e < 0 or e == p or e + 10 > len(raw):
            break
        name = raw[p:e].decode("utf-8", errors="replace")
        size, attr, _t, _dt = struct.unpack("<IBHH", raw[e + 1:e + 10])
        out.append((name.rstrip("/").rsplit("/", 1)[-1], size, attr))
        p = e + 10
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*", help="Path on the display, e.g. jump.emc")
    ap.add_argument("--clean-root", action="store_true",
                    help="Delete everything in root except Animation, bin, Default, DV_InterfaceSettings")
    ap.add_argument("--dry-run", action="store_true", help="Only show what would be deleted")
    ap.add_argument("--port", default="/dev/ttyACM0")
    ap.add_argument("-y", "--yes", action="store_true", help="No confirmation")
    a = ap.parse_args()

    if a.clean_root == bool(a.files):
        sys.exit("Entweder Dateien angeben ODER --clean-root benutzen")

    targets = []
    if a.files:
        targets = [f.strip().lstrip("/") for f in a.files]
        for t in targets:
            if not t or t.endswith("/"):
                sys.exit(f"Ungueltiger Dateiname: {t!r}")
            if is_protected(t):
                sys.exit(f"Geschuetzt (Werksprojekt): {t}")

    d = Display(a.port)
    try:
        d.ctrl(b"C\xff")
        d.ctrl(b"G\x01")
        d.drain(1.0)

        if a.clean_root:
            entries = list_dir(d, "/")
            names = {n.lower() for n, _, _ in entries}
            if "dv_interfacesettings" not in names:
                sys.exit("Root-Listing unplausibel (DV_InterfaceSettings fehlt), nichts geloescht")
            plan = []
            for name, size, attr in entries:
                if name in ("", ".", ".."):
                    continue
                if name.lower() in PROTECTED:
                    print(f"behalten   </{name}>")
                else:
                    plan.append((name, bool(attr & 0x10)))
            if not plan:
                print("Nichts zu loeschen.")
                return
            print("Wird geloescht:")
            for name, isdir in plan:
                print(f"  </{name}>{'/' if isdir else ''}")
            if a.dry_run:
                return
            if not a.yes and input("Wirklich loeschen? [j/N] ").strip().lower() != "j":
                sys.exit("Abgebrochen")
            for name, isdir in plan:
                if isdir:
                    d.cmd(f"#FDD </{name}>, 0\n".encode())
                else:
                    d.delete_file(name)
                print(f"geloescht  </{name}>")
        else:
            print("Deleting:")
            for t in targets:
                print(f"  </{t}>")
            if a.dry_run:
                return
            if not a.yes and input("Wirklich loeschen? [j/N] ").strip().lower() != "j":
                sys.exit("Abgebrochen")
            for t in targets:
                d.delete_file(t)
                print(f"geloescht </{t}>")
    finally:
        try:
            d.s.reset_input_buffer()
            d.ctrl(b"G\x00")
        except Exception:
            pass
        d.s.close()


if __name__ == "__main__":
    main()