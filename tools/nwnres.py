"""Small readers for Neverwinter Nights resource formats (KEY/BIF, 2DA, TLK, GFF, TGA, DDS, PLT)."""
import io
import struct
from pathlib import Path

from PIL import Image

EXT = {
    1: "bmp", 3: "tga", 4: "wav", 6: "plt", 7: "ini", 10: "txt", 2002: "mdl", 2009: "nss", 2010: "ncs",
    2012: "are", 2013: "set", 2014: "ifo", 2015: "bic", 2016: "wok", 2017: "2da", 2022: "txi",
    2023: "git", 2025: "uti", 2027: "utc", 2029: "dlg", 2030: "itp", 2032: "utt", 2033: "dds",
    2035: "uts", 2036: "ltr", 2037: "gff", 2038: "fac", 2040: "ute", 2042: "utd", 2044: "utp",
    2051: "utm", 2056: "jrl", 2058: "utw", 2060: "ssf", 2076: "tml", 2079: "jui", 2080: "ktx",
    2072: "mtr", 2073: "ktx", 2081: "png", 2082: "jpg",
}


class ResMan:
    """Indexes every resource in a game install. Later keys override earlier ones, then the ovr folder."""

    def __init__(self, root):
        self.root = Path(root)
        self.index = {}
        self._bif = {}
        for key in ("nwn_retail.key", "nwn_base.key"):
            if (self.root / "data" / key).exists():
                self._key(self.root / "data" / key)
        for folder in ("ovr",):
            for f in (self.root / folder).glob("*.*"):
                self.index[(f.stem.lower(), f.suffix[1:].lower())] = f

    def _key(self, path):
        d = path.read_bytes()
        nbif, nkey, obif, okey = struct.unpack_from("<4I", d, 8)
        bifs = []
        for i in range(nbif):
            _, off, ln, _ = struct.unpack_from("<IIHH", d, obif + 12 * i)
            name = d[off:off + ln].split(b"\0")[0].decode("latin1").replace("\\", "/")
            p = self.root / name
            bifs.append(p if p.exists() else self.root / "data" / Path(name).name)
        for i in range(nkey):
            ref, typ, rid = struct.unpack_from("<16sHI", d, okey + 22 * i)
            name = ref.split(b"\0")[0].decode("latin1").lower()
            self.index[(name, EXT.get(typ, str(typ)))] = (bifs[rid >> 20], rid & 0xFFFFF)

    def names(self, ext):
        return sorted(n for n, e in self.index if e == ext)

    def get(self, name, ext):
        loc = self.index.get((name.lower(), ext))
        if loc is None:
            return None
        if isinstance(loc, Path):
            return loc.read_bytes()
        path, idx = loc
        if path not in self._bif:
            f = open(path, "rb")
            head = f.read(20)
            nvar, _, ovar = struct.unpack_from("<3I", head, 8)
            f.seek(ovar)
            self._bif[path] = (f, f.read(16 * nvar))
        f, table = self._bif[path]
        _, off, size, _ = struct.unpack_from("<4I", table, 16 * idx)
        f.seek(off)
        return f.read(size)

    def image(self, name):
        """Load a texture by resref, trying the formats the game would."""
        for ext in ("png", "jpg", "tga", "dds"):
            d = self.get(name, ext)
            if d:
                return load_dds(d) if ext == "dds" else Image.open(io.BytesIO(d))
        return None


def load_dds(d):
    if d[:4] == b"DDS ":
        return Image.open(io.BytesIO(d))
    # BioWare's own headerless-ish DDS: width, height, channels, then DXT1/DXT5 blocks
    w, h, ch = struct.unpack_from("<3I", d, 0)
    four = b"DXT1" if ch == 3 else b"DXT5"
    size = max(1, w // 4) * max(1, h // 4) * (8 if ch == 3 else 16)
    head = struct.pack("<4s7I44x", b"DDS ", 124, 0x81007, h, w, size, 0, 0)
    head += struct.pack("<2I4s5I", 32, 4, four, 0, 0, 0, 0, 0) + struct.pack("<5I", 0x1000, 0, 0, 0, 0)
    return Image.open(io.BytesIO(head + d[20:20 + size]))


def load_plt(d):
    """PLT -> array (h, w, 2) of value, layer. Rows are stored bottom up."""
    import numpy as np  # only the extractor needs it, so building the site doesn't
    w, h = struct.unpack_from("<2I", d, 16)
    return np.frombuffer(d, np.uint8, w * h * 2, 24).reshape(h, w, 2)[::-1]


def parse_2da(text):
    """2DA text -> list of row dicts with lowercase column names; **** becomes None."""
    import re
    if isinstance(text, bytes):
        text = text.decode("latin1")
    lines = text.replace("\r", "\n").split("\n")
    lines = [l for l in lines[1:] if l.strip() and not l.upper().startswith("DEFAULT:")]
    if not lines:
        return []
    cols = [c.lower() for c in lines[0].split()]
    rows = []
    for l in lines[1:]:
        cells = [a if a or q else b for a, q, b in re.findall(r'"([^"]*)(")|(\S+)', l)][1:]
        cells += ["****"] * (len(cols) - len(cells))
        rows.append({c: (None if v == "****" else v) for c, v in zip(cols, cells)})
    return rows


def load_tlk(d):
    count, off = struct.unpack_from("<2I", d, 12)
    out = {}
    for i in range(count):
        flags, _, _, _, o, size, _ = struct.unpack_from("<I16s5I", d, 20 + 40 * i)
        if flags & 1 and size:
            out[i] = d[off + o:off + o + size].decode("cp1252", "replace")
    return out


_SIMPLE = {0: "<B", 1: "<b", 2: "<H", 3: "<h", 4: "<I", 5: "<i", 8: "<f"}


def load_gff(d):
    """Binary GFF -> plain dicts. Localised strings become {'strref': n, 'text': s}."""
    so, _, fo, _, lo, _, do, _, io_, _, li, _ = struct.unpack_from("<12I", d, 8)

    def field(i):
        typ, lab, raw = struct.unpack_from("<III", d, fo + 12 * i)
        name = d[lo + 16 * lab:lo + 16 * lab + 16].split(b"\0")[0].decode("latin1")
        if typ in _SIMPLE:
            return name, struct.unpack_from(_SIMPLE[typ], d, fo + 12 * i + 8)[0]
        p = do + raw
        if typ in (6, 7, 9):
            return name, struct.unpack_from({6: "<Q", 7: "<q", 9: "<d"}[typ], d, p)[0]
        if typ == 10:
            n = struct.unpack_from("<I", d, p)[0]
            return name, d[p + 4:p + 4 + n].decode("cp1252", "replace")
        if typ == 11:
            return name, d[p + 1:p + 1 + d[p]].decode("latin1").lower()
        if typ == 12:
            _, ref, n = struct.unpack_from("<IiI", d, p)
            p += 12
            text = None
            for _ in range(n):
                lang, ln = struct.unpack_from("<II", d, p)
                if text is None or lang == 0:
                    text = d[p + 8:p + 8 + ln].decode("cp1252", "replace")
                p += 8 + ln
            return name, {"strref": ref, "text": text}
        if typ == 14:
            return name, struc(raw)
        if typ == 15:
            n = struct.unpack_from("<I", d, li + raw)[0]
            return name, [struc(s) for s in struct.unpack_from(f"<{n}I", d, li + raw + 4)]
        return name, None

    def struc(i):
        sid, off, n = struct.unpack_from("<III", d, so + 12 * i)
        idx = [off] if n == 1 else struct.unpack_from(f"<{n}I", d, io_ + off)
        out = dict(field(k) for k in idx)
        out["_id"] = sid
        return out

    return struc(0)
