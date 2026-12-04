#!/usr/bin/env python3
"""Build fonts.bin: 2x-supersampled 1-bit bitmaps of the DejaVu Sans
glyphs the front page needs, at the six sizes/weights the layout uses.

Uses fontTools (build-time only) to get clean glyph coordinates.
The shipped main.py reads fonts.bin with pure stdlib.

fonts.bin layout (little-endian):

  0    b"MGNT"
  4    u16 version = 1
  6    u32 glyph count
  10   per slot (6 slots):
       u8  font size in px
       u8  weight (0 regular, 1 bold)
       u16 cell width, cell height (px)
       u32 n cells
       u32 advance table offset
       u32 bitmap table offset
  then: advance table  = n_cells x u16 (pixel advance)
        bitmap table    = n_cells x ceil(cellw*cellh/8) bytes,
                          LSB-first packed, row 0 on top

Bit 1 of a pixel = covered. Cells are anchored so the baseline sits
cellh-2 px from the bottom of the cell, so all slots align on one
baseline row within a text line.
"""
import struct
from pathlib import Path
from fontTools.ttLib import TTFont

DEJAVU = "/usr/share/fonts/truetype/dejavu"

INVENTORY = "".join(dict.fromkeys(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
    " .,;:!?'\"-+/()[]&%#@~=<>|…•·«»"
))

SLOTS = [  # (size_px, weight)
    (26, 0),   # masthead
    (18, 1),   # card titles
    (13, 0),   # card sublines
    (11, 1),   # sources / dateline
    (11, 0),   # footer
    (34, 1),   # the big date numeral
]

DIMS = {
    26: (20, 34),
    18: (22, 26),
    13: (16, 18),
    11: (13, 15),
    34: (34, 44),
}


def load_font(path):
    """Return (cp2gid, upem, metrics, edges_fn) using fontTools."""
    f = TTFont(path)
    upem = f['head'].unitsPerEm
    cmap = f.getBestCmap()
    go = f.getGlyphOrder()
    gmap = {name: i for i, name in enumerate(go)}
    cp2gid = {ord(ch): gmap[cmap[ord(ch)]] if ord(ch) in cmap else None
              for ch in INVENTORY}

    # hmtx
    hmtx = f['hmtx']
    n_glyphs = len(go)
    metrics = []
    for i in range(n_glyphs):
        name = go[i]
        if name in hmtx.metrics:
            adv, lsb = hmtx.metrics[name]
        else:
            adv, lsb = hmtx.metrics[go[-1]]
        metrics.append((adv, lsb))

    glyf = f['glyf']

    def edges_fn(gid):
        """Segment list (x0,y0,x1,y1) for even-odd fill of glyph gid.
        Coordinates are in TTF units, y-up, baseline at 0."""
        if gid is None or gid == 0:
            return []
        try:
            g = glyf[go[gid]]
        except (KeyError, IndexError):
            return []
        if g.isComposite():
            # Recurse into components
            segs = []
            for comp in g.components:
                segs += edges_fn(gmap.get(comp.glyphName, 0))
            return segs
        # Simple glyph: getCoordinates returns (coords, end_pts, flags)
        coords, end_pts, flags = g.getCoordinates(f)
        n_pts = len(coords)
        segs = []
        for c in range(len(end_pts)):
            if c == 0:
                start, stop = 0, end_pts[0] + 1
            else:
                start, stop = end_pts[c - 1] + 1, end_pts[c] + 1
            pts = list(coords[start:stop])
            for i in range(len(pts)):
                on0 = 1 if flags[i] & 1 else 0
                x0, y0 = pts[i]
                j = (i + 1) % len(pts)
                on1 = 1 if flags[j] & 1 else 0
                x1, y1 = pts[j]
                if on0:
                    if on1:
                        segs.append((x0, y0, x1, y1))
                    else:
                        mx = (x0 + x1) / 2
                        my = (y0 + y1) / 2
                        segs.append((x0, y0, mx, my))
                        segs.append((mx, my, x1, y1))
        return segs

    return cp2gid, upem, metrics, edges_fn


def render_slot(cp2gid, upem, metrics, edges_fn, size, chars, cellw, cellh):
    SS = 2
    adv_px = []
    bitmaps = []
    baseline = cellh - 2
    for ch in chars:
        gid = cp2gid.get(ord(ch))
        advance = 0
        cell = bytearray((cellw * cellh + 7) // 8)
        if gid:
            adv, _lsb = metrics[gid]
            advance = max(1, int(round(adv / upem * size)))
            segs = edges_fn(gid)
            scale = size / upem
            b0 = baseline * SS
            # Transform: TTF y-up -> screen y-down, baseline at b0
            tsegs = []
            for (x0, y0, x1, y1) in segs:
                s0 = x0 * scale
                t0 = b0 - y0 * scale
                s1 = x1 * scale
                t1 = b0 - y1 * scale
                tsegs.append((s0, t0, s1, t1))
            # Even-odd fill
            for yy in range(cellh):
                for sy in range(SS):
                    rowf = yy * SS + sy + 0.5
                    crossings = []
                    for (s0, t0, s1, t1) in tsegs:
                        if t0 == t1:
                            continue
                        if min(t0, t1) < rowf <= max(t0, t1):
                            xc = s0 + ((rowf - t0) / (t1 - t0)) * (s1 - s0)
                            crossings.append(xc * SS)
                    crossings.sort()
                    inside = False
                    for xx in range(cellw):
                        for sx in range(SS):
                            pxv = xx * SS + sx + 0.5
                            while crossings and crossings[0] <= pxv:
                                inside = not inside
                                crossings.pop(0)
                            if inside:
                                cell[(yy * cellw + xx) // 8] |= 1 << ((yy * cellw + xx) % 8)
        adv_px.append(advance)
        bitmaps.append(bytes(cell))
    return adv_px, bitmaps


def main():
    reg = load_font(f"{DEJAVU}/DejaVuSans.ttf")
    bold = load_font(f"{DEJAVU}/DejaVuSans-Bold.ttf")
    chars = INVENTORY
    dims = DIMS

    header = bytearray(b"MGNT" + struct.pack("<H", 1) + struct.pack("<I", len(chars)))
    tables = []
    for size, w in SLOTS:
        cellw, cellh = dims[size]
        font = reg if w == 0 else bold
        adv_px, bitmaps = render_slot(*font, size, chars, cellw, cellh)
        tables.append((cellw, cellh, struct.pack(f"<{len(chars)}H", *adv_px), b"".join(bitmaps)))
    for i, (size, w) in enumerate(SLOTS):
        cellw, cellh, advb, bmpb = tables[i]
        body_off = len(header) + 14 * len(SLOTS)
        off_adv = body_off + sum(len(t[2]) + len(t[3]) for t in tables[:i])
        off_bmp = off_adv + len(advb)
        header += struct.pack("<BBHHIII", size, w, cellw, cellh, len(chars), off_adv, off_bmp)
    blob = bytes(header) + b"".join(t[2] + t[3] for t in tables)
    Path("fonts.bin").write_bytes(blob)
    total_missing = 0
    for i, (size, w) in enumerate(SLOTS):
        advs = tables[i][2]
        miss = advs.count(b"\x00\x00")
        total_missing += miss
        print(f"slot {i}: size {size} {'bold' if w else 'regular'} "
              f"cells {len(chars)} cell {tables[i][0]}x{tables[i][1]} missing {miss}")
    print(f"fonts.bin: {len(blob)} bytes, total missing-glyph cells {total_missing}")


if __name__ == "__main__":
    main()
