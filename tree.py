#!/usr/bin/env python3
"""Zeigt den Inhalt eines EA uniTFT(s)(m) als Baum.
Beispiel: python3 tree.py --port /dev/ttyACM0 [--path /] [--raw]
"""
import argparse, struct, sys, time
import serial


def crc16(data, crc=0xFFFF):
    for b in data:
        crc = ((crc >> 8) | (crc << 8)) & 0xFFFF
        crc ^= b
        crc ^= (crc & 0xFF) >> 4
        crc ^= (crc << 12) & 0xFFFF
        crc ^= ((crc & 0xFF) << 5) & 0xFFFF
    return crc


def packet(kind, payload):
    p = bytes([kind]) + len(payload).to_bytes(2, "little") + payload
    return p + crc16(p).to_bytes(2, "little")


class Display:
    def __init__(self, port):
        self.s = serial.Serial(port, 115200, timeout=2)
        time.sleep(0.3)
        self.s.reset_input_buffer()

    def _ack(self, what):
        a = self.s.read(1)
        if a != b"\x06":
            raise RuntimeError(f"Kein ACK (bekam {a!r}) bei {what!r}")

    def cmd(self, payload):
        self.s.write(packet(0x13, payload))
        self._ack(payload[:40])

    def ctrl(self, payload):
        self.s.write(packet(0x14, payload))
        self._ack(payload)

    def drain(self, t=0.3):
        time.sleep(t)
        return self.s.read(self.s.in_waiting or 0)

    def sendbuffer(self):
        self.s.reset_input_buffer()
        self.ctrl(b"S")
        head = self.s.read(3)
        if len(head) < 3 or head[0] != 0x13:
            return b""
        n = int.from_bytes(head[1:3], "little")
        data = self.s.read(n)
        self.s.read(2)
        return data

    def listdir(self, path):
        self.cmd(f"#FDR <{path}>\n".encode())
        time.sleep(0.2)
        return self.sendbuffer()


def parse_fdr(raw):
    i = raw.find(b"\x1bFDR")
    if i < 0:
        return []
    i += 4
    out = []
    while i < len(raw):
        end = raw.find(b"\x00", i)
        if end < 0 or end == i:
            break
        name = raw[i:end].decode("latin-1")
        i = end + 1
        if i + 9 > len(raw):
            break
        size, attr, tm, dt = struct.unpack_from("<IBHH", raw, i)
        i += 9
        out.append((name, size, attr, tm, dt))
    return out


def fat_stamp(tm, dt):
    y, mo, d = 1980 + (dt >> 9), (dt >> 5) & 15, dt & 31
    h, mi, s = tm >> 11, (tm >> 5) & 63, (tm & 31) * 2
    return f"{y:04d}-{mo:02d}-{d:02d} {h:02d}:{mi:02d}:{s:02d}"


def walk(d, path, prefix, show_raw, stats):
    raw = d.listdir(path)
    if show_raw:
        print(f"RAW {path}: {raw[:120]!r}")
    entries = parse_fdr(raw)
    entries.sort(key=lambda e: (not (e[2] & 0x10), e[0].lower()))
    for n, (name, size, attr, tm, dt) in enumerate(entries):
        base = name.rstrip("/").split("/")[-1]
        last = n == len(entries) - 1
        branch = "└── " if last else "├── "
        is_dir = bool(attr & 0x10)
        if is_dir:
            print(f"{prefix}{branch}{base}/")
            stats["dirs"] += 1
            sub = path.rstrip("/") + "/" + base
            walk(d, sub, prefix + ("    " if last else "│   "), show_raw, stats)
        else:
            print(f"{prefix}{branch}{base}  ({size} B, {fat_stamp(tm, dt)})")
            stats["files"] += 1
            stats["bytes"] += size


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default="/dev/ttyACM0")
    ap.add_argument("--path", default="/")
    ap.add_argument("--raw", action="store_true", help="Rohdaten je Ordner zeigen")
    a = ap.parse_args()

    d = Display(a.port)
    stats = {"dirs": 0, "files": 0, "bytes": 0}
    try:
        d.ctrl(b"C\xff")
        d.ctrl(b"G\x01")
        d.drain(1.0)
        print(a.path)
        walk(d, a.path, "", a.raw, stats)
        print(f"\n{stats['dirs']} Ordner, {stats['files']} Dateien, {stats['bytes']} Bytes")
    finally:
        try:
            d.s.reset_input_buffer()
            d.ctrl(b"G\x00")
        except Exception:
            pass
        d.s.close()


if __name__ == "__main__":
    main()