#!/usr/bin/env python3
"""Unpack and pack 1C ordinary form containers (Form.bin) without external dependencies."""

import argparse
import os
import struct
import sys
from pathlib import Path

END_MARKER = 0x7FFFFFFF
DEFAULT_BLOCK_SIZE = 512


def _read_block_chain(data: bytes, offset: int) -> bytes:
    out = bytearray()
    total = None
    while offset != END_MARKER:
        hdr = data[offset : offset + 31].decode("ascii")
        parts = hdr.strip().split()
        t_sz = int(parts[0], 16)
        p_sz = int(parts[1], 16)
        nxt = int(parts[2], 16)
        if total is None:
            total = t_sz
        out.extend(data[offset + 31 : offset + 31 + p_sz])
        offset = nxt
    return bytes(out[: total or 0])


def _make_block(payload: bytes, page_size: int | None = None) -> bytes:
    total = len(payload)
    p_sz = max(total, page_size or 0)
    header = f"\r\n{total:08x} {p_sz:08x} {END_MARKER:08x} \r\n".encode("ascii")
    padding = b"\x00" * (p_sz - total)
    return header + payload + padding


def unpack_form_bin(form_bin_path: Path) -> None:
    data = form_bin_path.read_bytes()
    toc = _read_block_chain(data, 16)
    out_dir = form_bin_path.parent / "Form"
    out_dir.mkdir(parents=True, exist_ok=True)
    for i in range(0, len(toc), 12):
        hdr_addr, body_addr, _ = struct.unpack_from("<III", toc, i)
        hdr_raw = _read_block_chain(data, hdr_addr)
        name = hdr_raw[20:].decode("utf-16-le").rstrip("\x00")
        body = _read_block_chain(data, body_addr)
        target_name = "Module.bsl" if name.lower() == "module" else name
        (out_dir / target_name).write_bytes(body)


def pack_form_bin(form_bin_path: Path) -> None:
    src_dir = form_bin_path.parent / "Form"
    form_file = src_dir / "form"
    module_file = src_dir / "Module.bsl"
    if not form_file.exists() or not module_file.exists():
        raise FileNotFoundError(f"Expected 'form' and 'Module.bsl' in {src_dir}")

    entries = [
        ("form", form_file.read_bytes()),
        ("module", module_file.read_bytes()),
    ]

    # File header (16 bytes) + TOC block (31 + 24 = 55 bytes, padded to DEFAULT_BLOCK_SIZE)
    file_header = struct.pack("<IIII", END_MARKER, DEFAULT_BLOCK_SIZE, 2, 0)
    toc_placeholder = _make_block(b"\x00" * (12 * len(entries)), DEFAULT_BLOCK_SIZE)
    cur_offset = len(file_header) + len(toc_placeholder)

    toc_bytes = bytearray()
    body_chunks = bytearray()

    for name, content in entries:
        # Entry header: 8 bytes ctime + 8 bytes mtime + 4 bytes reserved + UTF-16LE name + 4 zero bytes
        name_utf16 = name.encode("utf-16-le")
        hdr_payload = b"\x00" * 20 + name_utf16 + b"\x00\x00\x00\x00"
        hdr_block = _make_block(hdr_payload)
        hdr_addr = cur_offset
        cur_offset += len(hdr_block)
        body_chunks.extend(hdr_block)

        body_block = _make_block(content)
        body_addr = cur_offset
        cur_offset += len(body_block)
        body_chunks.extend(body_block)

        toc_bytes.extend(struct.pack("<III", hdr_addr, body_addr, END_MARKER))

    toc_block = _make_block(bytes(toc_bytes), DEFAULT_BLOCK_SIZE)
    form_bin_path.write_bytes(file_header + toc_block + bytes(body_chunks))


def main() -> int:
    parser = argparse.ArgumentParser(description="Unpack/pack 1C Form.bin files")
    parser.add_argument("action", choices=["unpack", "pack"])
    parser.add_argument("root", type=Path, help="Root directory to scan for Form.bin")
    args = parser.parse_args()

    found = sorted(args.root.rglob("Form.bin"))
    if not found:
        print(f"No Form.bin files found under {args.root}")
        return 0

    for fb in found:
        if args.action == "unpack":
            unpack_form_bin(fb)
            print(f"Unpacked: {fb}")
        else:
            pack_form_bin(fb)
            print(f"Packed:   {fb}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
