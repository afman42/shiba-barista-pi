#!/usr/bin/env python3
"""Run: python3.13 verify.py. Independent PNG and determinism checks."""
import hashlib
import os
from pathlib import Path
import resource
import struct
import subprocess
import sys
import time
import zlib

ROOT = Path(__file__).resolve().parent


def validate(png):
    assert png[:8] == b'\x89PNG\r\n\x1a\n'
    assert len(png) < 1024 * 1024
    offset, chunks, compressed = 8, [], bytearray()
    while offset < len(png):
        size = struct.unpack_from('>I', png, offset)[0]
        kind = png[offset + 4:offset + 8]
        data = png[offset + 8:offset + 8 + size]
        crc = struct.unpack_from('>I', png, offset + 8 + size)[0]
        assert crc == zlib.crc32(kind + data) & 0xffffffff
        chunks.append(kind)
        if kind == b'IHDR':
            assert struct.unpack('>IIBBBBB', data) == (1024, 1024, 8, 2, 0, 0, 0)
        if kind == b'IDAT':
            compressed.extend(data)
        offset += size + 12
    assert chunks == [b'IHDR', b'IDAT', b'IEND']
    assert offset == len(png)
    raw = zlib.decompress(compressed)
    assert len(raw) == (1024 * 3 + 1) * 1024
    assert all(raw[y * 3073] == 0 for y in range(1024))
    # Nonblank image and broad warm/teal palette rather than empty canvas.
    pixels = set(raw[y * 3073 + 1 + x * 3:y * 3073 + 4 + x * 3]
                 for y in range(0, 1024, 8) for x in range(0, 1024, 8))
    assert len(pixels) > 200


def main():
    output = ROOT / 'out'
    env = {**os.environ, 'MAKEFUN_OUTPUT_DIR': str(output)}
    runs = []
    for _ in range(2):
        start = time.monotonic()
        subprocess.run([sys.executable, '-P', '-s', str(ROOT / 'main.py')],
                       cwd=ROOT, env=env, check=True)
        elapsed = time.monotonic() - start
        assert elapsed < 20, elapsed
        data = (output / 'entry.png').read_bytes()
        validate(data)
        runs.append(data)
        print(f'Render: {elapsed:.3f} s')
    assert runs[0] == runs[1]
    corrupted = bytearray(runs[0])
    corrupted[45] ^= 1
    try:
        validate(corrupted)
    except AssertionError:
        pass
    else:
        raise AssertionError('Corrupt PNG accepted')
    assert (ROOT / '.makefun/owner.json').read_bytes() == (
        b'{"wallet": "87bZzCYxv3u2WZuWACP8RCbwvBX1hq1Ja7aRiHqW6Hpt"}\n')
    assert (ROOT / '.gitignore').read_bytes() == b'out/\n'
    print(f'PNG: {len(runs[0])} bytes, 1024x1024 RGB8; CRC/decompression PASS')
    print('Determinism PASS; SHA256:', hashlib.sha256(runs[0]).hexdigest())
    print('Peak child RSS:', resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss, 'KiB')
    print('Python:', sys.version.split()[0])


if __name__ == '__main__':
    main()
