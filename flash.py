#!/usr/bin/env python3
"""Flashes a folder (f.e .emc-Macros) via USB-CDC on a EA uniTFTm.

Example:
  python3 flash.py ./projekt --check --restart
"""
import argparse, sys, time
from pathlib import Path
import serial
import re

CHUNK = 900   # Waits per Paket (Maximum according to Doku: 2042 Bytes per Paket)

def crc16(data, crc=0xFFFF):
    for b in data:
        crc = ((crc >> 8) | (crc << 8)) & 0xFFFF
        crc ^= b
        crc ^= (crc & 0xFF) >> 4
        crc ^= (crc << 12) & 0xFFFF
        crc ^= ((crc & 0xFF) << 5) & 0xFFFF
    return crc

def packet(kind: int, payload: bytes) -> bytes:
    p = bytes([kind]) + len(payload).to_bytes(2, "little") + payload
    return p + crc16(p).to_bytes(2, "little")

class Display:
    def __init__(self, port):
        self.s = serial.Serial(port, 115200, timeout=2)
        time.sleep(0.3)
        self.s.reset_input_buffer()

    def delete_file(self, remote: str):
        self.cmd(f"#FFD <{remote}>\n".encode())

    def cmd(self, payload: bytes, retries=5):
        pkt = packet(0x13, payload)
        for i in range(retries):
            self.s.write(pkt)
            a = self.s.read(1)
            if a == b"\x06":
                return
            if a != b"\x15":
                break
            time.sleep(0.05 * (i + 1))
            self.s.reset_input_buffer()
        raise RuntimeError(f"Kein ACK (bekam {a!r}) bei {payload[:40]!r}")

    def ctrl(self, payload: bytes):
        """DC4-Control paket (0x14), z. B. 'G', 'C', 'B'."""
        self.s.write(packet(0x14, payload))
        a = self.s.read(1)
        if a != b"\x06":
            raise RuntimeError(f"No ACK on Control paket {payload!r}")

    def drain(self, t=0.3):
        time.sleep(t)
        return self.s.read(self.s.in_waiting or 0)

    def sendbuffer(self) -> bytes:
        self.s.reset_input_buffer()
        self.ctrl(b"S")
        head = self.s.read(3)
        if len(head) < 3 or head[0] != 0x13:
            return b""
        n = int.from_bytes(head[1:3], "little")
        data = self.s.read(n)
        self.s.read(2)
        return data

    def write_file(self, remote: str, data: bytes):
        self.cmd(f"#FWO <{remote}>, 0, 1\n".encode())
        for i in range(0, len(data), CHUNK):
            part = data[i:i + CHUNK]
            self.cmd(f"#FWD {len(part)},".encode() + part + b"\n")
        self.cmd(b"#FWC\n")

    def read_file(self, remote: str) -> bytes:
        self.cmd(f"#FRO <{remote}>\n".encode())
        self.cmd(b"#FRD\n")
        time.sleep(0.3)
        raw = b""
        while True:
            part = self.sendbuffer()
            if not part:
                break
            raw += part
        self.cmd(b"#FRC\n")
        i = raw.find(b"\x1bFRD")
        if i >= 0:
            n = int.from_bytes(raw[i + 4:i + 8], "little")
            return raw[i + 8:i + 8 + n]
        return raw
    
    def list_root_emc(self):
        """Names of all .emc files directly in the display root."""
        self.cmd(b"#FDR </>\n")
        time.sleep(0.3)
        raw = self.sendbuffer()
        text = raw.decode("latin-1", errors="replace")
        names = set()
        for m in re.finditer(r"[^\s<>:\"|?*/\\\x00-\x1f]+\.emc", text, re.I):
            names.add(m.group(0))
        return sorted(names), raw

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--port", default="/dev/ttyACM0")
    ap.add_argument("--prefix", default="", help="Goal folder on the Display")
    ap.add_argument("--ext", nargs="*", default=None,
                    help="Only .emc endings, f.e. --ext .emc .txt (Standard: alle Dateien)")
    ap.add_argument("--check", action="store_true", help="Read data after upload")
    ap.add_argument("--restart", action="store_true", help="Restart the display after upload")
    ap.add_argument("--dry-run", action="store_true", help="Only show what would be sent")
    ap.add_argument("--clear", action="store_true",
                    help="Delete matching files on the display before upload")
    ap.add_argument("--clean", action="store_true",
                    help="Delete ALL .emc files in the display root before upload")
    ap.add_argument("--dry-run-clean", dest="dry_run_clean", action="store_true",
                    help="With --clean: only list what would be deleted")
    ap.add_argument("--eol", choices=["keep", "lf", "crlf"], default="keep",
                    help="Line endings: keep = send file 1:1 (default)")
    ap.add_argument("--strip-final-newline", action="store_true",
                    help="Remove trailing newline at end of file")
    a = ap.parse_args()

    root = Path(a.folder)
    if not root.is_dir():
        sys.exit(f"{root} is not a Folder")
    files = sorted(p for p in root.rglob("*") if p.is_file()
                   and (a.ext is None or p.suffix.lower() in a.ext))
    if not files:
        sys.exit("No fitting files found")

    def remote(p: Path) -> str:
        rel = p.relative_to(root).as_posix()
        return f"{a.prefix.strip('/')}/{rel}" if a.prefix else rel

    if a.dry_run:
        for p in files:
            print(f"{p}  ->  <{remote(p)}>  ({p.stat().st_size} Bytes)")
        return

    d = Display(a.port)
    try:
        d.ctrl(b"C\xff")                 # Cancel running Macros/Wait-instructions
        d.ctrl(b"G\x01")                 # Request port explicitly
        d.drain(1.0)
        
        if a.clean:
            names, raw = d.list_root_emc()
            if not names:
                print("No .emc in root. Raw response:", raw[:300])
            for n in names:
                if a.dry_run_clean:
                    print(f"was deleted </{n}>")
                else:
                    d.delete_file(n)
                    print(f"deleted </{n}>")
        
        if a.clear:
            for p in files:
                d.delete_file(remote(p))
                print(f"geloescht <{remote(p)}>")
        bad = []
        for p in files:
            data = p.read_bytes()
            if a.eol == "lf":
                data = data.replace(b"\r\n", b"\n")
            elif a.eol == "crlf":
                data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
            if a.strip_final_newline:
                data = data.rstrip(b"\r\n")
            if p.suffix.lower() == ".emc" and not data.endswith(b"\n"):
                data += b"\n"
            r = remote(p)
            print(f"-> <{r}> ({len(data)} Bytes)", end=" ", flush=True)
            ok = False
            back = b""
            for attempt in range(3):
                d.write_file(r, data)
                if not a.check:
                    ok = True
                    break
                back = d.read_file(r)
                ok = data == back
                if ok:
                    break
                d.drain(0.5)
            print("OK" if ok else f"Deviation back={back!r}", end="")
            if not ok:
                bad.append(r)
            print()
        d.ctrl(b"G\x00")                 # give eclusive Access
        if bad:
            print("Deviations on:", *bad, sep="\n  ")
        if a.restart:
            # Reset drops USB, so no ACK may arrive
            #d.s.write(packet(0x14, b"B\x00"))
            d.s.write(packet(0x13, b"#XFB 0\n"))
            d.s.flush()
            print("Restart sent (USB will reconnect)")
    finally:
        try:
            d.s.reset_input_buffer()
            d.ctrl(b"G\x00")
        except Exception:
            pass
        d.s.close()

if __name__ == "__main__":
    main()
