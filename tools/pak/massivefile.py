"""AquaMark3 / Massive Development MASSIVEFILE .pak reader/writer (session 12).

Format (from the loader in aquamark.exe at 0x64b180):
  header 0x54 bytes: 'MASSIVEFILE\\0', u16 3, u16 3, u32 count, copyright text.
  table: count records of 0x84 bytes: name[128] (obfuscated, NUL terminated) + u32 size (obfuscated).
  data: files back to back right after the table, in table order (offset = sum of previous sizes).
  KEY = the 64-byte string at '%d.pak' in aquamark.exe (copied to a global by the loader).
  record i:
    name: bytes minus KEY[(start + j) % 64], start = ((-29 - 31*i) ^ 0xFFFFFFE5) & 63, until NUL.
    size: u32 minus u32 at KEY[k:k+4], k = ((0x41 + 13*i) ^ 0x1B74) % 60.

usage:
  python massivefile.py list    <aquamark.exe> <pak>
  python massivefile.py extract <aquamark.exe> <pak> <out_dir> [substring filter]
"""
import struct, sys, os

_KEY_ANCHOR = b"pJKj3w4DoM"
HEADER = 0x54
REC = 0x84


def load_key(exe_path):
    e = open(exe_path, "rb").read()
    i = e.find(_KEY_ANCHOR)
    if i < 0:
        raise ValueError("pak key not found in " + exe_path)
    key = e[i:i + 64]
    assert len(key) == 64
    return key


def _name_start(i):
    return ((-29 - 31 * i) ^ 0xFFFFFFE5) & 63


def _size_key(i):
    return ((0x41 + 13 * i) ^ 0x1B74) % 60


def read_pak(path, key):
    """-> (header bytes, [(name, offset, size)]) with absolute offsets."""
    b = open(path, "rb").read()
    if not b.startswith(b"MASSIVEFILE\0") or struct.unpack_from("<HH", b, 12) != (3, 3):
        raise ValueError("not a MASSIVEFILE v3.3 pak: " + path)
    n = struct.unpack_from("<I", b, 0x10)[0]
    pos = HEADER + n * REC
    out = []
    for i in range(n):
        rec = b[HEADER + i * REC:HEADER + (i + 1) * REC]
        s, name = _name_start(i), bytearray()
        for j in range(128):
            c = (rec[j] - key[(s + j) % 64]) & 255 if rec[j] else 0
            if c == 0:
                break
            name.append(c)
        k = _size_key(i)
        size = (struct.unpack_from("<I", rec, 128)[0] - struct.unpack_from("<I", key, k)[0]) & 0xFFFFFFFF
        out.append((bytes(name).decode("latin-1"), pos, size))
        pos += size
    if pos != len(b):
        raise ValueError("size check failed: table ends data at %d, file is %d bytes" % (pos, len(b)))
    return b[:HEADER], out


def write_pak(path, header, files, key):
    """files: [(name, bytes)] in the order to store. Inverse of read_pak."""
    hdr = bytearray(header)
    struct.pack_into("<I", hdr, 0x10, len(files))
    table, blob = bytearray(), bytearray()
    for i, (name, data) in enumerate(files):
        raw = name.encode("latin-1")
        assert len(raw) < 128, name
        s = _name_start(i)
        rec = bytearray(REC)
        for j, c in enumerate(raw):
            rec[j] = (c + key[(s + j) % 64]) & 255
        k = _size_key(i)
        struct.pack_into("<I", rec, 128, (len(data) + struct.unpack_from("<I", key, k)[0]) & 0xFFFFFFFF)
        table += rec
        blob += data
    with open(path, "wb") as f:
        f.write(hdr + table + blob)


if __name__ == "__main__":
    mode, exe, pak = sys.argv[1], sys.argv[2], sys.argv[3]
    key = load_key(exe)
    _, files = read_pak(pak, key)
    if mode == "list":
        for name, off, size in files:
            print("%10d %s" % (size, name))
    elif mode == "extract":
        out, flt = sys.argv[4], (sys.argv[5] if len(sys.argv) > 5 else "")
        data = open(pak, "rb").read()
        for name, off, size in files:
            if flt in name:
                dst = os.path.join(out, name.replace("\\", "/"))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                open(dst, "wb").write(data[off:off + size])
