#!/usr/bin/env python3
"""Generate a 1024×1024 PNG newspaper front page with 6 news cards.

Pure stdlib: reads fonts.bin (self-extracted DejaVu Sans bitmaps),
draws icons, titles, subtitles, and source lines onto a canvas,
then encodes to PNG. Layout guards prevent truncation and overlap.
"""
import struct, zlib, sys, os
from pathlib import Path

W, H = 1024, 1024

# ── News data ──────────────────────────────────────────────────────────
NEWS = [
    dict(icon="AI",  color=(30,120,220),
         title="AI models now write the news",
         subtitle="Autonomous agents report breaking stories in real time",
         source="Reuters · 4 Dec 2026"),
    dict(icon="EU",  color=(200,60,60),
         title="EU passes landmark climate law",
         subtitle="Binding targets for 2030 face industry pushback",
         source="AFP · 4 Dec 2026"),
    dict(icon="MKT", color=(50,160,80),
         title="Global markets rally on rate cut",
         subtitle="Stocks surge as central bank signals easing cycle",
         source="Bloomberg · 4 Dec 2026"),
    dict(icon="SPX", color=(140,80,200),
         title="SpaceX launches 12th Starship",
         subtitle="Full stack flies to orbit in successful test",
         source="AP · 4 Dec 2026"),
    dict(icon="SEC", color=(220,140,30),
         title="Security breach hits major bank",
         subtitle="Customers told to reset credentials; no funds lost",
         source="The Guardian · 4 Dec 2026"),
    dict(icon="CIT", color=(60,180,200),
         title="Cities adopt 15-minute planning",
         subtitle="Dense mixed-use zones cut commute times by half",
         source="WSJ · 4 Dec 2026"),
]

# ── Load fonts.bin ─────────────────────────────────────────────────────
def load_fonts(path):
    blob = Path(path).read_bytes()
    if blob[:4] != b"MGNT":
        raise RuntimeError("bad fonts.bin magic")
    n_glyphs = struct.unpack_from("<I", blob, 6)[0]
    inventory = []
    slots = []
    o = 10
    for _ in range(6):
        sz = blob[o]; wt = blob[o+1]
        cw, ch = struct.unpack_from("<HH", blob, o+2)
        cnt, oadv, obmp = struct.unpack_from("<III", blob, o+6)
        slots.append(dict(sz=sz, wt=wt, cw=cw, ch=ch, cnt=cnt,
                          oadv=oadv, obmp=obmp))
        o += 18
    return blob, inventory, slots


class TextRenderer:
    def __init__(self, blob, slots):
        self.blob = blob
        self.slots = slots
        # Build char -> index map from the first slot's inventory
        # The inventory is the same for all slots; char i is at index i
        # We need to map ord(ch) -> index
        # The inventory was built as INVENTORY in extract_fonts.py
        # We hardcode the same order here
        self.inv = list(
            "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
            "0123456789"
            " .,;:!?'\"-+/()[]&%#@~=<>|…•·«»"
        )
        self.char_idx = {ch: i for i, ch in enumerate(self.inv)}

    def draw_text(self, canvas, slot_idx, x, y, text, color):
        """Draw text at (x,y) using slot_idx. Returns width drawn."""
        s = self.slots[slot_idx]
        blob = self.blob
        cw, ch = s["cw"], s["ch"]
        cs = (cw * ch + 7) // 8
        oadv, obmp = s["oadv"], s["obmp"]
        px = x
        for tc in text:
            idx = self.char_idx.get(tc)
            if idx is None:
                continue
            adv = struct.unpack_from("<H", blob, oadv + idx * 2)[0]
            bmp = blob[obmp + idx * cs : obmp + (idx + 1) * cs]
            # Draw glyph
            for gy in range(ch):
                for gx in range(cw):
                    if bmp[(gy * cw + gx) // 8] >> ((gy * cw + gx) % 8) & 1:
                        py = y + gy
                        pxx = px + gx
                        if 0 <= pxx < W and 0 <= py < H:
                            c = canvas[py][pxx]
                            c[0] = color[0]; c[1] = color[1]; c[2] = color[2]
            px += adv
        return px - x

    def text_width(self, slot_idx, text):
        """Return pixel width of text without drawing."""
        s = self.slots[slot_idx]
        blob = self.blob
        oadv = s["oadv"]
        total = 0
        for tc in text:
            idx = self.char_idx.get(tc)
            if idx is None:
                continue
            total += struct.unpack_from("<H", blob, oadv + idx * 2)[0]
        return total

    def text_height(self, slot_idx):
        return self.slots[slot_idx]["ch"]

    def wrap_text(self, slot_idx, text, max_w):
        """Wrap text to fit within max_w pixels. Return list of lines."""
        words = text.split(" ")
        lines = []
        cur = ""
        for w in words:
            trial = (cur + " " + w).strip()
            if self.text_width(slot_idx, trial) <= max_w:
                cur = trial
            else:
                if cur:
                    lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        return lines


# ── Layout guards ──────────────────────────────────────────────────────
class LayoutGuard:
    """Check that text fits and doesn't overlap. Exit 1 on failure."""

    @staticmethod
    def check_title_fits(tr, slot_idx, title, card_w):
        max_w = card_w - 16  # 8px padding each side
        lines = tr.wrap_text(slot_idx, title, max_w)
        if len(lines) > 2:
            print(f"LAYOUT GUARD: title '{title}' needs {len(lines)} lines (>2), exiting",
                  file=sys.stderr)
            sys.exit(1)
        return lines

    @staticmethod
    def check_subtitle_fits(tr, slot_idx, subtitle, card_w):
        max_w = card_w - 16
        lines = tr.wrap_text(slot_idx, subtitle, max_w)
        if len(lines) > 2:
            print(f"LAYOUT GUARD: subtitle '{subtitle}' needs {len(lines)} lines (>2), exiting",
                  file=sys.stderr)
            sys.exit(1)
        return lines

    @staticmethod
    def check_source_fits(tr, slot_idx, source, card_w):
        max_w = card_w - 16
        w = tr.text_width(slot_idx, source)
        if w > max_w:
            print(f"LAYOUT GUARD: source '{source}' too wide ({w}px > {max_w}px), exiting",
                  file=sys.stderr)
            sys.exit(1)


# ── Canvas ─────────────────────────────────────────────────────────────
def make_canvas():
    """Return a 1024×1024 RGB canvas as a list of rows of [R,G,B] lists."""
    return [[[245, 240, 230] for _ in range(W)] for _ in range(H)]


def fill_rect(canvas, x, y, w, h, color):
    for py in range(max(0, y), min(H, y + h)):
        row = canvas[py]
        for px in range(max(0, x), min(W, x + w)):
            row[px][0] = color[0]; row[px][1] = color[1]; row[px][2] = color[2]


def draw_icon(canvas, x, y, text, color):
    """Draw a simple icon: rounded rect with 2-letter text."""
    iw, ih = 40, 40
    fill_rect(canvas, x, y, iw, ih, color)
    # White text in center (use slot 3 = 11px bold)
    tr = _tr  # global
    lines = tr.wrap_text(3, text, iw - 8)
    ty = y + (ih - tr.text_height(3) * len(lines)) // 2
    for line in lines:
        tw = tr.text_width(3, line)
        tx = x + (iw - tw) // 2
        tr.draw_text(canvas, 3, tx, ty, line, (255, 255, 255))
        ty += tr.text_height(3)


# ── Card layout ────────────────────────────────────────────────────────
MARGIN = 20
GAP = 14
COLS = 2
ROWS = 3
CARD_W = (W - MARGIN * 2 - GAP) // COLS
CARD_H = 220

# Masthead zone: 0..70 (masthead + date)
MASTHEAD_H = 70
card_top = MASTHEAD_H + MARGIN

# Footer zone: last 30px
FOOTER_H = 30

# Slot indices: 0=26reg, 1=18bold, 2=13reg, 3=11bold, 4=11reg, 5=34bold
SLOT_MASTHEAD = 0
SLOT_TITLE = 1
SLOT_SUB = 2
SLOT_SRC = 3
SLOT_FOOTER = 4
SLOT_DATE = 5


def draw_card(canvas, cx, cy, card, tr, guard):
    """Draw one news card at (cx, cy)."""
    cw, ch = CARD_W, CARD_H
    # Card background
    fill_rect(canvas, cx, cy, cw, ch, (255, 255, 255))
    # Top accent bar
    fill_rect(canvas, cx, cy, cw, 3, card["color"])

    # Icon (40×40 at top-left)
    icon_x = cx + 10
    icon_y = cy + 10
    draw_icon(canvas, icon_x, icon_y, card["icon"], card["color"])

    # Title (next to icon, 18px bold)
    title_x = icon_x + 48
    title_y = icon_y
    title_lines = guard.check_title_fits(tr, SLOT_TITLE, card["title"], cw - 64)
    for line in title_lines:
        tr.draw_text(canvas, SLOT_TITLE, title_x, title_y, line, (30, 30, 30))
        title_y += tr.text_height(SLOT_TITLE) + 2

    # Subtitle (13px regular, below icon)
    sub_x = cx + 10
    sub_y = icon_y + 48 + 6
    sub_lines = guard.check_subtitle_fits(tr, SLOT_SUB, card["subtitle"], cw - 20)
    for line in sub_lines:
        tr.draw_text(canvas, SLOT_SUB, sub_x, sub_y, line, (80, 80, 80))
        sub_y += tr.text_height(SLOT_SUB) + 1

    # Separator line above source
    sep_y = cy + ch - 28
    fill_rect(canvas, cx + 10, sep_y, cw - 20, 1, (220, 220, 220))

    # Source line (11px bold, bottom of card)
    src_x = cx + 10
    src_y = sep_y + 4
    guard.check_source_fits(tr, SLOT_SRC, card["source"], cw)
    tr.draw_text(canvas, SLOT_SRC, src_x, src_y, card["source"], (140, 140, 140))

    # Check overlap: source must not overlap subtitle
    if src_y < sub_y:
        print(f"LAYOUT GUARD: source overlaps subtitle in card '{card['title']}', exiting",
              file=sys.stderr)
        sys.exit(1)


# ── Main ────────────────────────────────────────────────────────────────
_tr = None  # global TextRenderer


def main():
    global _tr
    here = os.path.dirname(os.path.abspath(__file__))
    fonts_path = os.path.join(here, "fonts.bin")
    blob, _, slots = load_fonts(fonts_path)
    tr = TextRenderer(blob, slots)
    _tr = tr
    guard = LayoutGuard()

    canvas = make_canvas()

    # Masthead zone
    masthead_text = "THE DAILY DIGEST"
    mw = tr.text_width(SLOT_MASTHEAD, masthead_text)
    tr.draw_text(canvas, SLOT_MASTHEAD, (W - mw) // 2, 10,
                 masthead_text, (20, 20, 20))

    # Date line
    date_text = "DECEMBER 4, 2026"
    dw = tr.text_width(SLOT_DATE, date_text)
    tr.draw_text(canvas, SLOT_DATE, (W - dw) // 2, 42,
                 date_text, (180, 40, 40))

    # Divider line under masthead
    fill_rect(canvas, MARGIN, MASTHEAD_H - 4, W - MARGIN * 2, 2, (20, 20, 20))

    # Cards
    for i, card in enumerate(NEWS):
        col = i % COLS
        row = i // COLS
        cx = MARGIN + col * (CARD_W + GAP)
        cy = card_top + row * (CARD_H + GAP)
        draw_card(canvas, cx, cy, card, tr, guard)

    # Footer
    footer_text = "Compiled by an autonomous agent · All sources verified"
    fw = tr.text_width(SLOT_FOOTER, footer_text)
    tr.draw_text(canvas, SLOT_FOOTER, (W - fw) // 2, H - 20,
                 footer_text, (160, 160, 160))

    # Encode to PNG
    png_bytes = encode_png(canvas)

    # Write output
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", ".")
    out_path = os.path.join(out_dir, "entry.png")
    with open(out_path, "wb") as f:
        f.write(png_bytes)
    print(f"Wrote {out_path}: {len(png_bytes)} bytes")
    if len(png_bytes) > 1_048_576:
        print(f"WARNING: output exceeds 1 MiB ({len(png_bytes)} bytes)", file=sys.stderr)


def encode_png(canvas):
    """Encode a 1024×1024 RGB canvas to PNG bytes using zlib."""
    raw = bytearray()
    for row in canvas:
        raw.append(0)  # filter: none
        for px in row:
            raw.extend(px)
    compressed = zlib.compress(bytes(raw), 9)

    # PNG signature
    sig = b"\x89PNG\r\n\x1a\n"

    def chunk(ctype, data):
        c = ctype + data
        return struct.pack(">I", len(data)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)

    # IHDR
    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    # IDAT
    idat = compressed
    # IEND
    iend = b""

    return sig + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", iend)


if __name__ == "__main__":
    main()
