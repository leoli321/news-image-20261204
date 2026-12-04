#!/usr/bin/env python3
"""Sum up Friday 4 December 2026's world news in one 1024x1024 image.

Pure standard library. Draws a newspaper front page: masthead with the
date, six story cards (each with a hand-drawn pictogram, headline and
verified fact line), and a sources footer. Glyphs come from fonts.bin,
bitmap glyphs extracted from DejaVu Sans at build time.
Writes $MAKEFUN_OUTPUT_DIR/entry.png (default /output/entry.png).
"""
import os
import struct
import zlib

W, H = 1024, 1024

PAPER = (246, 241, 231)
INK = (26, 26, 26)
MUTED = (96, 90, 78)
NAVY = (20, 33, 61)
GOLD = (201, 162, 39)
CARD = (255, 255, 255)
BORDER = (216, 210, 196)
RED = (180, 35, 24)
TEAL = (15, 118, 110)
SAFFRON = (185, 110, 12)
PURPLE = (91, 63, 148)
GREEN = (46, 125, 50)


# ---------------------------------------------------------------- PNG output
def _chunk(tag, data):
    out = struct.pack(">I", len(data)) + tag + data
    out += struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    return out


def write_png(path, px):
    """px: bytearray of W*H*3 RGB bytes, row-major, top to bottom."""
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += px[y * stride:(y + 1) * stride]
    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    data = (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr)
            + _chunk(b"IDAT", zlib.compress(bytes(raw), 6))
            + _chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(data)


# ------------------------------------------------------------------- canvas
class Canvas:
    def __init__(self):
        self.px = bytearray(PAPER * (W * H))

    def _off(self, x, y):
        return (y * W + x) * 3

    def set(self, x, y, c):
        if 0 <= x < W and 0 <= y < H:
            o = self._off(x, y)
            self.px[o:o + 3] = bytes(c)

    def fill_rect(self, x, y, w, h, c):
        x0, y0 = max(x, 0), max(y, 0)
        x1, y1 = min(x + w, W), min(y + h, H)
        if x1 <= x0 or y1 <= y0:
            return
        row = bytes(c) * (x1 - x0)
        for yy in range(y0, y1):
            o = self._off(x0, yy)
            self.px[o:o + len(row)] = row

    def rect(self, x, y, w, h, c, t=1):
        self.fill_rect(x, y, w, t, c)
        self.fill_rect(x, y + h - t, w, t, c)
        self.fill_rect(x, y, t, h, c)
        self.fill_rect(x + w - t, y, t, h, c)

    def hline(self, x, y, w, c, t=1):
        self.fill_rect(x, y, w, t, c)

    def vline(self, x, y, h, c, t=1):
        self.fill_rect(x, y, t, h, c)

    def line(self, x0, y0, x1, y1, c, t=1):
        dx, dy = abs(x1 - x0), abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err, x, y = dx - dy, x0, y0
        r = t // 2
        while True:
            self.fill_rect(x - r, y - r, t, t, c)
            if x == x1 and y == y1:
                break
            e2 = 2 * err
            if e2 > -dy:
                err -= dy
                x += sx
            if e2 < dx:
                err += dx
                y += sy

    def disc(self, cx, cy, r, c):
        for yy in range(cy - r, cy + r + 1):
            dx = int((r * r - (yy - cy) ** 2) ** 0.5)
            self.fill_rect(cx - dx, yy, 2 * dx + 1, 1, c)

    def ellipse(self, cx, cy, rx, ry, c):
        for yy in range(cy - ry, cy + ry + 1):
            t = 1.0 - ((yy - cy) / ry) ** 2
            if t < 0:
                continue
            dx = int(rx * (t ** 0.5))
            self.fill_rect(cx - dx, yy, 2 * dx + 1, 1, c)

    def triangle(self, pts, c):
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        for yy in range(min(ys), max(ys) + 1):
            xs_at = []
            for i in range(3):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % 3]
                if y0 == y1:
                    continue
                if (y0 <= yy < y1) or (y1 <= yy < y0):
                    xs_at.append(x0 + (yy - y0) * (x1 - x0) / (y1 - y0))
            if len(xs_at) >= 2:
                a, b = int(min(xs_at)), int(max(xs_at))
                self.fill_rect(a, yy, b - a + 1, 1, c)

    def star(self, cx, cy, r_out, r_in, points, c, rot=-90.0):
        import math
        pts = []
        for i in range(points * 2):
            r = r_out if i % 2 == 0 else r_in
            a = math.radians(rot + i * 180.0 / points)
            pts.append((int(cx + r * math.cos(a)), int(cy + r * math.sin(a))))
        for i in range(len(pts)):
            self.triangle([ (cx, cy), pts[i], pts[(i + 1) % len(pts)] ], c)


# --------------------------------------------------------------------- font
class Font:
    def __init__(self, data, size, bold):
        self.size = size
        self.bold = bold
        self.glyphs = {}
        self.ascent = 0
        self.descent = 0
        pos = 4
        (nfonts,) = struct.unpack_from("<H", data, pos)
        pos += 2
        for _ in range(nfonts):
            sz, bd, asc, desc, n = struct.unpack_from("<BBHHH", data, pos)
            pos += 8  # "<BBHHH" is 8 bytes
            glyphs = {}
            for _ in range(n):
                cp, adv, bx, by, w, h = struct.unpack_from("<IhhhHH", data, pos)
                pos += 14
                nbytes = (w * h + 7) // 8
                bits = data[pos:pos + nbytes]
                pos += nbytes
                glyphs[cp] = (adv, bx, by, w, h, bits)
            if sz == size and bool(bd) == bold:
                self.glyphs = glyphs
                self.ascent = asc
                self.descent = desc

    def width(self, text):
        total = 0
        for ch in text:
            g = self.glyphs.get(ord(ch))
            if g:
                total += g[0]
        return total

    def draw(self, cv, x, baseline_y, text, color):
        cx = x
        for ch in text:
            g = self.glyphs.get(ord(ch))
            if g is None:
                continue
            adv, bx, by, w, h, bits = g
            top = baseline_y - self.ascent + by
            for yy in range(h):
                row = bits[(yy * w) // 8:(yy * w + w + 7) // 8 + 1]
                for xx in range(w):
                    bitpos = yy * w + xx
                    if bits[bitpos // 8] >> (7 - bitpos % 8) & 1:
                        cv.set(cx + bx + xx, top + yy, color)
            cx += adv
        return cx


FONTS = {}


def font(size, bold):
    key = (size, bold)
    if key not in FONTS:
        here = os.path.dirname(os.path.abspath(__file__))
        with open(os.path.join(here, "fonts.bin"), "rb") as f:
            FONTS[key] = Font(f.read(), size, bold)
    return FONTS[key]


def wrap(text, fnt, maxw):
    words = text.split(" ")
    lines, cur = [], ""
    for word in words:
        trial = word if not cur else cur + " " + word
        if fnt.width(trial) <= maxw or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


# -------------------------------------------------------------------- icons
def icon_capitol(cv, x, y, s, c):
    # Dome, columns and steps of a capitol building.
    cv.ellipse(x + s // 2, y + s // 4, s // 4, s // 5, c)
    cv.fill_rect(x + s // 4, y + s // 4, s // 2, s // 8, c)
    cv.vline(x + s // 2, y + 2, s // 8, c, 3)
    cv.disc(x + s // 2, y + 2, 3, GOLD)
    for i in range(4):
        cx = x + s // 4 + i * (s // 6)
        cv.vline(cx, y + s // 2, s // 4, c, 4)
    cv.fill_rect(x + s // 5, y + 3 * s // 4, 3 * s // 5, s // 12, c)
    cv.fill_rect(x + s // 6, y + 3 * s // 4 + s // 12, 2 * s // 3, s // 12, c)


def icon_blast(cv, x, y, s, c):
    # City block under a blast star, with smoke.
    cv.fill_rect(x + s // 8, y + s // 3, s // 4, 2 * s // 3 - s // 3 + s // 6, c)
    cv.fill_rect(x + s // 2, y + s // 2, s // 4, s // 2 - s // 6, c)
    cv.fill_rect(x + 3 * s // 8, y + 5 * s // 8, s // 8, s // 4, PAPER)
    cv.disc(x + s // 4, y + s // 5, s // 10, MUTED)
    cv.disc(x + s // 3, y + s // 8, s // 12, MUTED)
    cv.star(x + 3 * s // 4, y + s // 4, s // 4, s // 9, 8, (232, 90, 20))


def icon_chip(cv, x, y, s, c):
    # Microchip with pins and the letters AI.
    cv.fill_rect(x + s // 5, y + s // 5, 3 * s // 5, 3 * s // 5, c)
    cv.fill_rect(x + s // 3, y + s // 3, s // 3, s // 3, (30, 41, 59))
    for i in range(3):
        off = s // 5 + i * s // 5
        cv.fill_rect(x + off, y + s // 10, 4, s // 10, c)
        cv.fill_rect(x + off, y + 4 * s // 5, 4, s // 10, c)
        cv.fill_rect(x + s // 10, y + off, s // 10, 4, c)
        cv.fill_rect(x + 4 * s // 5, y + off, s // 10, 4, c)
    f = font(17, True)
    tw = f.width("AI")
    f.draw(cv, x + s // 2 - tw // 2, y + s // 2 + 8, "AI", (255, 255, 255))


def icon_ballot(cv, x, y, s, c):
    # Ballot box with a ticked paper slip.
    cv.fill_rect(x + s // 6, y + s // 2, 2 * s // 3, s // 3, c)
    cv.fill_rect(x + s // 4, y + s // 2 - s // 12, s // 2, s // 12, c)
    cv.fill_rect(x + s // 3, y + s // 6, s // 3, s // 3, (255, 255, 255))
    cv.rect(x + s // 3, y + s // 6, s // 3, s // 3, INK, 2)
    cv.line(x + s // 3 + 4, y + s // 3, x + s // 3 + 9, y + s // 3 + 8, RED, 4)
    cv.line(x + s // 3 + 9, y + s // 3 + 8, x + 2 * s // 3 - 4, y + s // 6 + 4, RED, 4)


def icon_scales(cv, x, y, s, c):
    # Scales of justice.
    cv.vline(x + s // 2, y + s // 8, 3 * s // 5, c, 4)
    cv.hline(x + s // 6, y + s // 5, 2 * s // 3, c, 4)
    cv.fill_rect(x + s // 3, y + 4 * s // 5, s // 3, s // 12, c)
    for cx in (x + s // 6, x + 5 * s // 6):
        cv.line(cx, y + s // 5, cx - s // 10, y + s // 2, c, 3)
        cv.line(cx, y + s // 5, cx + s // 10, y + s // 2, c, 3)
        cv.ellipse(cx, y + s // 2, s // 9, s // 16, c)
    cv.disc(x + s // 2, y + s // 8, 4, GOLD)


def icon_chess(cv, x, y, s, c):
    # 4x4 board with a king.
    cell = s // 5
    ox, oy = x + s // 10, y + s // 6
    for r in range(4):
        for col in range(4):
            if (r + col) % 2 == 0:
                cv.fill_rect(ox + col * cell, oy + r * cell, cell, cell, c)
            else:
                cv.fill_rect(ox + col * cell, oy + r * cell, cell, cell, PAPER)
    cv.rect(ox, oy, 4 * cell, 4 * cell, INK, 2)
    kx, ky = ox + 2 * cell + cell // 2, oy + cell + cell // 2
    cv.disc(kx, ky - 6, 7, GOLD)
    cv.fill_rect(kx - 8, ky - 2, 16, 12, GOLD)
    cv.fill_rect(kx - 11, ky + 10, 22, 4, GOLD)


ICONS = [icon_capitol, icon_blast, icon_chip, icon_ballot, icon_scales, icon_chess]

STORIES = [
    dict(tag="UNITED STATES", accent=NAVY, icon=0,
         head="Senate nears deal to avert US shutdown",
         sub="Funding runs out on Dec 11. Both parties say a deal is in reach.",
         place="WASHINGTON"),
    dict(tag="UKRAINE", accent=RED, icon=1,
         head="Russian strike hits Kyiv shopping mall",
         sub="Four people killed as a mall is hit on a third day of attacks on Kyiv.",
         place="KYIV"),
    dict(tag="TECH \u00b7 CHINA", accent=TEAL, icon=2,
         head="Huang admits chips smuggled to China",
         sub="Huang concedes computers with Nvidia chips are being smuggled to China.",
         place="WASHINGTON"),
    dict(tag="INDIA", accent=SAFFRON, icon=3,
         head="India passes women's quota bills",
         sub="Rajya Sabha votes 177-65 for 33% women's quota; Lok Sabha to grow to 850.",
         place="NEW DELHI"),
    dict(tag="FRANCE", accent=PURPLE, icon=4,
         head="Ex-Assad aide charged in France",
         sub="Bassam al-Hassan faces war-crimes charges over the 2013 chemical attacks in Syria.",
         place="PARIS"),
    dict(tag="CHESS", accent=GREEN, icon=5,
         head="Gukesh held again in Game 8",
         sub="A 41-move draw leaves Sindarov ahead 5-3 with six games left in Geneva.",
         place="GENEVA"),
]


# -------------------------------------------------------------------- layout
def draw_card(cv, x, y, w, h, story):
    accent = story["accent"]
    cv.fill_rect(x, y, w, h, CARD)
    cv.rect(x, y, w, h, BORDER, 1)
    cv.fill_rect(x, y, w, 6, accent)
    f_tag = font(17, True)
    f_tag.draw(cv, x + 18, y + 34, story["tag"], accent)
    # Pictogram in a tinted square, top right.
    ix, iy, isize = x + w - 18 - 84, y + 16, 84
    tint = tuple(235 + (c - 235) // 4 for c in accent)
    cv.fill_rect(ix, iy, isize, isize, tint)
    cv.rect(ix, iy, isize, isize, BORDER, 1)
    ICONS[story["icon"]](cv, ix + 4, iy + 4, isize - 8, accent)
    # Headline, wrapped to two lines beside the icon.
    f_head = font(27, True)
    head_w = w - 18 - isize - 18 - 18
    lines = wrap(story["head"], f_head, head_w)[:2]
    by = y + 76
    for ln in lines:
        f_head.draw(cv, x + 18, by, ln, INK)
        by += 33
    cv.hline(x + 18, y + 138, w - 36, BORDER, 1)
    # Fact line, wrapped to three lines across the card.
    f_sub = font(19, False)
    sub_lines = wrap(story["sub"], f_sub, w - 36)[:2]  # two lines max: never touch the dateline
    by = y + 172
    for ln in sub_lines:
        f_sub.draw(cv, x + 18, by, ln, (58, 54, 48))
        by += 25
    f_place = font(16, False)
    f_place.draw(cv, x + 18, y + h - 20, story["place"], MUTED)


def main():
    cv = Canvas()
    # Masthead.
    cv.fill_rect(0, 0, W, 148, NAVY)
    cv.fill_rect(0, 148, W, 4, GOLD)
    f_kick = font(16, False)
    kick = "MAKE.FUN \u00b7 THE WORLD IN ONE PICTURE"
    f_kick.draw(cv, (W - f_kick.width(kick)) // 2, 30, kick, (201, 162, 39))
    f_title = font(46, True)
    title = "THE WORLD IN ONE PICTURE"
    f_title.draw(cv, (W - f_title.width(title)) // 2, 84, title, (255, 255, 255))
    f_date = font(34, True)
    date = "FRIDAY 4 DECEMBER 2026"
    f_date.draw(cv, (W - f_date.width(date)) // 2, 128, date, (201, 162, 39))
    # Story cards: 2 columns x 3 rows.
    cw, chh, gap = 476, 258, 12
    for i, story in enumerate(STORIES):
        cx = 24 + (i % 2) * (cw + 24)
        cy = 164 + (i // 2) * (chh + gap)
        draw_card(cv, cx, cy, cw, chh, story)
    # Footer.
    f_foot = font(16, False)
    foot = "Six stories that defined the day  \u00b7  Sources: Reuters \u00b7 AFP \u00b7 ANI"
    f_foot.draw(cv, (W - f_foot.width(foot)) // 2, 992, foot, MUTED)
    outdir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(outdir, exist_ok=True)
    write_png(os.path.join(outdir, "entry.png"), cv.px)


if __name__ == "__main__":
    main()
