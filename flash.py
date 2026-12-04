#!/usr/bin/env python3
"""Flasht einen Ordner (z. B. .emc-Makros) per USB-CDC auf ein EA uniTFTm.

Beispiel:
  python3 unitft_flash.py ./projekt --check --restart
"""
import argparse, sys, time
from pathlib import Path
import serial

CHUNK = 900   # Nutzdaten pro Paket (Maximum laut Doku: 2042 Bytes pro Paket)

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

    def cmd(self, payload: bytes):
        """DC3-Paket, wartet auf ACK (0x06)."""
        self.s.write(packet(0x13, payload))
        a = self.s.read(1)
        if a != b"\x06":
            raise RuntimeError(f"Kein ACK (bekam {a!r}) bei {payload[:40]!r}")

    def ctrl(self, payload: bytes):
        """DC4-Steuerpaket (0x14), z. B. 'G', 'C', 'B'."""
        self.s.write(packet(0x14, payload))
        a = self.s.read(1)
        if a != b"\x06":
            raise RuntimeError(f"Kein ACK auf Steuerpaket {payload!r}")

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
        size = max(4096, (len(data) + 1023) // 1024 * 1024)
        self.cmd(f"#FWO <{remote}>, 0, 1, {size}\n".encode())
        for i in range(0, len(data), CHUNK):
            part = data[i:i + CHUNK]
            # ACHTUNG: Binaerformat von #FWD ist in der Doku nicht genau beschrieben
            self.cmd(f"#FWD {len(part)},".encode() + part + b"\n")
        self.cmd(b"#FWC\n")

    def read_file(self, remote: str) -> bytes:
        self.cmd(f"#FRO <{remote}>\n".encode())
        self.cmd(b"#FRD\n")
        time.sleep(0.3)
        data = self.sendbuffer()
        self.cmd(b"#FRC\n")
        return data

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--port", default="/dev/ttyACM0")
    ap.add_argument("--prefix", default="", help="Zielordner auf dem Display, z. B. 'Projekt'")
    ap.add_argument("--ext", nargs="*", default=None,
                    help="nur diese Endungen, z. B. --ext .emc .txt (Standard: alle Dateien)")
    ap.add_argument("--check", action="store_true", help="Dateien nach dem Schreiben zurücklesen")
    ap.add_argument("--restart", action="store_true", help="Display danach neu starten")
    ap.add_argument("--dry-run", action="store_true", help="nur anzeigen, was gesendet würde")
    a = ap.parse_args()

    root = Path(a.folder)
    if not root.is_dir():
        sys.exit(f"{root} ist kein Ordner")
    files = sorted(p for p in root.rglob("*") if p.is_file()
                   and (a.ext is None or p.suffix.lower() in a.ext))
    if not files:
        sys.exit("Keine passenden Dateien gefunden")

    def remote(p: Path) -> str:
        rel = p.relative_to(root).as_posix()
        return f"{a.prefix.strip('/')}/{rel}" if a.prefix else rel

    if a.dry_run:
        for p in files:
            print(f"{p}  ->  <{remote(p)}>  ({p.stat().st_size} Bytes)")
        return

    d = Display(a.port)
    try:
        d.ctrl(b"C\xff")                 # laufende Makros/Wartebefehle abbrechen
        d.ctrl(b"G\x01")                 # Schnittstelle exklusiv anfordern
        d.drain()
        bad = []
        for p in files:
            data = p.read_bytes().replace(b"\r\n", b"\n")
            r = remote(p)
            print(f"-> <{r}> ({len(data)} Bytes)", end=" ", flush=True)
            d.write_file(r, data)
            if a.check:
                back = d.read_file(r)
                ok = data in back
                print("OK" if ok else "ABWEICHUNG", end="")
                if not ok:
                    bad.append(r)
            print()
        d.ctrl(b"G\x00")                 # exklusiven Zugriff freigeben
        if bad:
            print("Abweichungen bei:", *bad, sep="\n  ")
        if a.restart:
            # Beim Reset trennt das Modul USB, ein ACK kommt evtl. nie an
            d.s.write(packet(0x14, b"B\x00"))
            d.s.flush()
            print("Neustart gesendet (USB meldet sich neu an)")
    finally:
        d.s.close()

if __name__ == "__main__":
    main()
