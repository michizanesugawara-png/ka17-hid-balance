#!/usr/bin/env python3
"""Offline reproduction for the exact KA17 V2.25 DFU binary; never communicates with hardware."""
import argparse
import hashlib
import struct
from pathlib import Path

EXPECTED_DFU = "2006917650ccb6207e9be52a3202f24d727c293b5e3f3c10f4ad044231ee8213"
EXPECTED_ESP = "e0e5da04b783ccca87a3e76ed3682140dfae56396a5e6f233eef90af1165dbfa"
START, INSERT, INSERT_LEN = 0x4C78C, 0x7FE0C, 100

def extract(raw):
    if len(raw) != 811008 or hashlib.sha256(raw).hexdigest() != EXPECTED_DFU:
        raise ValueError("Unexpected DFU binary; this tool only supports the verified V2.25 file.")
    decoded = raw.translate(bytes((i >> 4) | ((i & 15) << 4) for i in range(256)))
    data = decoded[:INSERT] + decoded[INSERT+INSERT_LEN:]
    data = data[START:]
    if data[0] != 0xE9 or data[1] != 6 or data[23] != 1:
        raise ValueError("Unexpected ESP image header")
    pos, checksum, segments = 24, 0xEF, []
    for _ in range(data[1]):
        addr, size = struct.unpack_from("<II", data, pos)
        pos += 8
        if size > len(data)-pos:
            raise ValueError("Segment exceeds file length")
        content = data[pos:pos+size]
        segments.append((addr, content))
        for byte in content:
            checksum ^= byte
        pos += size
    end = ((pos+16)//16)*16
    if data[end-1] != checksum or hashlib.sha256(data[:end]).digest() != data[end:end+32]:
        raise ValueError("ESP checksum or appended SHA-256 mismatch")
    image = data[:end+32]
    if len(image) != 304800 or hashlib.sha256(image).hexdigest() != EXPECTED_ESP:
        raise ValueError("Recovered image hash mismatch")
    return image, segments

def analysis_elf(segments):
    # Section-only ELF for disassembly, not a bootable/flashing image.
    names = b"\0"
    records = []
    data = bytearray(52)
    for i, (addr, content) in enumerate(segments):
        name_offset = len(names)
        names += f".seg{i}".encode()+b"\0"
        while len(data)%4:
            data.append(0)
        offset = len(data)
        data.extend(content)
        flags = 6 if addr >> 24 in (0x42, 0x40) else 3
        records.append((name_offset,1,flags,addr,offset,len(content),0,0,4,0))
    name_offset = len(names)
    names += b".shstrtab\0"
    offset = len(data)
    data.extend(names)
    while len(data)%4:
        data.append(0)
    shoff = len(data)
    data.extend(bytes(40))
    for record in records+[(name_offset,3,0,0,offset,len(names),0,0,1,0)]:
        data.extend(struct.pack("<10I",*record))
    data[:52] = struct.pack("<16sHHIIIIIHHHHHH",
        b"\x7fELF\x01\x01\x01"+bytes(9),2,243,1,0,0,shoff,1,52,0,0,40,
        len(records)+2,len(records)+1)
    return bytes(data)

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("dfu", type=Path)
    ap.add_argument("--out", type=Path, default=Path("local-analysis"))
    args = ap.parse_args()
    image, segments = extract(args.dfu.read_bytes())
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out/"esp32c3.bin").write_bytes(image)
    (args.out/"esp32c3-analysis.elf").write_bytes(analysis_elf(segments))
    print("Validated ESP image:", len(image), hashlib.sha256(image).hexdigest())
    for addr, content in segments:
        print(f"0x{addr:08X} {len(content):7d} bytes")
    print("Offline analysis only. Do not flash generated files.")
if __name__ == "__main__":
    main()
