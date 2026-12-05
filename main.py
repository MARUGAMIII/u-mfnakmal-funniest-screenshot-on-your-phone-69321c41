#!/usr/bin/env python3
"""Funniest Screenshot On Your Phone.

Draws one phone chat screenshot, procedurally, with the Python standard
library only: Mom asks how to take a screenshot, then proudly sends a
screenshot of herself asking how to take a screenshot.

Everything (canvas, rounded shapes, a hand-built stroke font, the PNG
encoder) is written from scratch here. Output is deterministic: the same
bytes on every run. The picture is written to /output/entry.png, or to a
path given as the first argument (used for local testing).
"""

import math
import os
import struct
import sys
import zlib

# ---------------------------------------------------------------- canvas

SS = 2                      # supersampling factor for antialiasing
W, H = 576, 1024            # final picture size (phone portrait)
CW, CH = W * SS, H * SS     # internal canvas size


class Canvas:
    def __init__(self, w, h, bg):
        self.w, self.h = w, h
        self.px = bytearray(bytes(bg) * (w * h))

    def _span(self, x0, x1, y, rgb):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, x0)
        x1 = min(self.w - 1, x1)
        if x1 < x0:
            return
        i = (y * self.w + x0) * 3
        n = x1 - x0 + 1
        self.px[i:i + 3 * n] = bytes(rgb) * n

    def rect(self, x, y, w, h, rgb):
        """Filled rectangle, coordinates in final-image pixels."""
        x0, y0 = round(x * SS), round(y * SS)
        x1, y1 = round((x + w) * SS) - 1, round((y + h) * SS) - 1
        for yy in range(y0, y1 + 1):
            self._span(x0, x1, yy, rgb)

    def rrect(self, x, y, w, h, r, rgb):
        """Filled rounded rectangle (final-image pixels)."""
        x0, y0 = x * SS, y * SS
        x1, y1 = (x + w) * SS, (y + h) * SS
        rr = min(r * SS, (x1 - x0) / 2, (y1 - y0) / 2)
        for yy in range(round(y0), round(y1)):
            cy = yy + 0.5
            dy = 0.0
            if cy < y0 + rr:
                dy = y0 + rr - cy
            elif cy > y1 - rr:
                dy = cy - (y1 - rr)
            inset = rr - math.sqrt(max(0.0, rr * rr - dy * dy)) if dy else 0.0
            self._span(round(x0 + inset), round(x1 - inset) - 1, yy, rgb)

    def circle(self, cx, cy, r, rgb):
        cx, cy, r = cx * SS, cy * SS, r * SS
        for yy in range(round(cy - r), round(cy + r) + 1):
            dy = yy + 0.5 - cy
            if abs(dy) > r:
                continue
            dx = math.sqrt(r * r - dy * dy)
            self._span(round(cx - dx), round(cx + dx) - 1, yy, rgb)

    def ring(self, cx, cy, r, width, rgb):
        """Circle outline, drawn as stamped discs along the rim."""
        steps = max(24, int(2 * math.pi * r * SS))
        for i in range(steps + 1):
            a = 2 * math.pi * i / steps
            self.circle(cx + r * math.cos(a), cy + r * math.sin(a),
                        width / 2, rgb)

    def line(self, x0, y0, x1, y1, width, rgb):
        """Thick round-capped segment (final-image pixels)."""
        dist = math.hypot(x1 - x0, y1 - y0)
        steps = max(1, int(dist * SS * 1.5))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t,
                        width / 2, rgb)

    def polyline(self, pts, width, rgb):
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            self.line(ax, ay, bx, by, width, rgb)

    def downsample(self):
        """Box-filter SS x SS blocks down to the final size. Returns rows."""
        rows = []
        px, cw = self.px, self.w
        for y in range(H):
            row = bytearray(W * 3)
            for x in range(W):
                r = g = b = 0
                for dy in range(SS):
                    base = ((y * SS + dy) * cw + x * SS) * 3
                    for dx in range(SS):
                        i = base + dx * 3
                        r += px[i]
                        g += px[i + 1]
                        b += px[i + 2]
                o = x * 3
                n = SS * SS
                row[o] = r // n
                row[o + 1] = g // n
                row[o + 2] = b // n
            rows.append(bytes(row))
        return rows


def write_png(path, rows, w, h):
    raw = b"".join(b"\x00" + row for row in rows)

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


# ------------------------------------------------------------------- font
# A rounded single-stroke font drawn by hand on a grid where the baseline
# is y=0, x-height is 7 and cap height is 10. Each glyph is a list of
# strokes; each stroke is a list of (x, y) points. Text is rendered by
# stamping discs along the strokes, which gives soft, phone-like lettering.

def arc(cx, cy, rx, ry, a0, a1, n=18):
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n)))
            for i in range(n + 1)]


def bowl(cx, cy, rx, ry):
    return arc(cx, cy, rx, ry, 0, 360, 28)


GLYPHS = {
    # lowercase
    "a": (6.6, [bowl(2.9, 3.5, 2.7, 3.5), [(5.6, 7), (5.6, 0)]]),
    "b": (6.6, [[(0.7, 10), (0.7, 0)], bowl(3.4, 3.5, 2.7, 3.5)]),
    "c": (6.4, [arc(3.2, 3.5, 2.8, 3.5, 52, 308)]),
    "d": (6.6, [bowl(2.9, 3.5, 2.7, 3.5), [(5.6, 10), (5.6, 0)]]),
    "e": (6.4, [arc(3.2, 3.5, 2.8, 3.5, 8, 332), [(0.5, 3.9), (5.9, 3.9)]]),
    "f": (4.6, [[(5.2, 9.6), (3.6, 10.2), (2.3, 9.2), (2.1, 7), (2.1, 0)],
                [(0.6, 6.2), (4.6, 6.2)]]),
    "g": (6.6, [bowl(2.9, 3.8, 2.7, 3.4),
                [(5.6, 7), (5.6, -1.2), (4.6, -2.6), (2.4, -3.0),
                 (0.9, -2.3)]]),
    "h": (6.6, [[(0.7, 10), (0.7, 0)],
                [(0.7, 4.6), (1.6, 6.6), (3.4, 7.1), (5.1, 6.4),
                 (5.6, 4.4), (5.6, 0)]]),
    "i": (3.4, [[(1.7, 7), (1.7, 0)], bowl(1.7, 9.4, 0.55, 0.55)]),
    "j": (4.2, [[(3.2, 7), (3.2, -1.2), (2.2, -2.7), (0.7, -2.8)],
                bowl(3.2, 9.4, 0.55, 0.55)]),
    "k": (6.4, [[(0.7, 10), (0.7, 0)], [(5.6, 7), (1.2, 3.0)],
                [(2.4, 4.3), (5.8, 0)]]),
    "l": (3.4, [[(1.7, 10), (1.7, 0.8), (2.3, 0.1), (3.1, 0.2)]]),
    "m": (9.6, [[(0.7, 7), (0.7, 0)],
                [(0.7, 4.8), (1.7, 6.8), (3.4, 7.1), (4.4, 6.2),
                 (4.6, 4.4), (4.6, 0)],
                [(4.6, 4.8), (5.6, 6.8), (7.3, 7.1), (8.3, 6.2),
                 (8.5, 4.4), (8.5, 0)]]),
    "n": (6.6, [[(0.7, 7), (0.7, 0)],
                [(0.7, 4.8), (1.7, 6.8), (3.5, 7.1), (5.2, 6.3),
                 (5.6, 4.4), (5.6, 0)]]),
    "o": (6.6, [bowl(3.3, 3.5, 2.9, 3.5)]),
    "p": (6.6, [[(0.7, 7), (0.7, -3)], bowl(3.4, 3.5, 2.7, 3.5)]),
    "q": (6.6, [bowl(2.9, 3.5, 2.7, 3.5),
                [(5.6, 7), (5.6, -2.2), (6.3, -3.0)]]),
    "r": (5.6, [[(0.7, 7), (0.7, 0)],
                [(0.7, 4.6), (1.8, 6.7), (3.8, 7.1), (5.2, 6.2)]]),
    "s": (6.0, [[(5.3, 6.1), (4.1, 7.1), (2.2, 7.2), (1.0, 6.2),
                 (1.1, 4.9), (2.4, 4.0), (4.3, 3.1), (5.2, 2.1),
                 (4.7, 0.7), (3.0, -0.1), (1.4, 0.2), (0.6, 1.1)]]),
    "t": (5.4, [[(2.7, 9.6), (2.7, 1.4), (3.3, 0.3), (4.6, 0.2)],
                [(0.7, 6.4), (4.9, 6.4)]]),
    "u": (6.6, [[(0.7, 7), (0.7, 2.2), (1.5, 0.5), (3.3, 0.0),
                 (5.0, 0.9), (5.6, 2.6), (5.6, 7)],
                [(5.6, 2.6), (5.6, 0)]]),
    "v": (6.4, [[(0.4, 7), (3.1, 0), (5.9, 7)]]),
    "w": (8.6, [[(0.3, 7), (1.9, 0), (3.7, 5.6), (5.4, 0), (7.6, 7)]]),
    "x": (6.2, [[(0.5, 7), (5.6, 0)], [(5.6, 7), (0.5, 0)]]),
    "y": (6.4, [[(0.4, 7), (3.1, 2.6), (5.9, 7)],
                [(3.1, 2.6), (2.3, -1.0), (1.1, -2.8)]]),
    "z": (6.2, [[(0.6, 7), (5.6, 7), (0.6, 0), (5.6, 0)]]),
    # uppercase (only what the scene needs, plus a few friends)
    "A": (7.0, [[(0.3, 0), (3.4, 10), (6.5, 0)], [(1.7, 3.4), (5.1, 3.4)]]),
    "D": (7.0, [[(0.7, 10), (0.7, 0)],
                [(0.7, 10), (3.9, 9.8), (5.9, 7.2), (5.9, 2.8),
                 (3.9, 0.2), (0.7, 0)]]),
    "H": (7.0, [[(0.7, 10), (0.7, 0)], [(6.0, 10), (6.0, 0)],
                [(0.7, 5), (6.0, 5)]]),
    "I": (4.4, [[(2.2, 10), (2.2, 0)], [(0.7, 10), (3.7, 10)],
                [(0.7, 0), (3.7, 0)]]),
    "M": (8.2, [[(0.5, 0), (0.5, 10), (3.9, 4.2), (7.3, 10), (7.3, 0)]]),
    "O": (7.4, [bowl(3.7, 5, 3.2, 5)]),
    "P": (6.8, [[(0.7, 10), (0.7, 0)],
                [(0.7, 10), (4.0, 10), (5.8, 8.4), (5.7, 6.2),
                 (4.0, 4.9), (0.7, 4.9)]]),
    "R": (6.8, [[(0.7, 10), (0.7, 0)],
                [(0.7, 10), (4.0, 10), (5.8, 8.4), (5.7, 6.2),
                 (4.0, 4.9), (0.7, 4.9)],
                [(3.6, 4.9), (6.1, 0)]]),
    "B": (6.8, [[(0.7, 10), (0.7, 0)],
                [(0.7, 10), (3.8, 10), (5.4, 8.6), (5.2, 6.6),
                 (3.8, 5.4), (0.7, 5.4)],
                [(3.8, 5.4), (5.7, 4.2), (5.8, 1.8), (4.2, 0.1),
                 (0.7, 0)]]),
    "C": (7.0, [arc(3.6, 5, 3.1, 5, 48, 312)]),
    "E": (6.4, [[(5.8, 10), (0.7, 10), (0.7, 0), (5.8, 0)],
                [(0.7, 5.2), (4.8, 5.2)]]),
    "F": (6.2, [[(5.8, 10), (0.7, 10), (0.7, 0)],
                [(0.7, 5.4), (4.6, 5.4)]]),
    "G": (7.4, [arc(3.7, 5, 3.2, 5, 45, 330), [(3.9, 4.2), (6.7, 4.2),
                                                (6.7, 1.2)]]),
    "J": (5.6, [[(4.6, 10), (4.6, 2.2), (3.6, 0.4), (1.6, 0.2),
                 (0.5, 1.4)]]),
    "K": (6.8, [[(0.7, 10), (0.7, 0)], [(6.0, 10), (1.2, 4.6)],
                [(2.8, 6.0), (6.2, 0)]]),
    "L": (6.0, [[(0.7, 10), (0.7, 0), (5.8, 0)]]),
    "N": (7.4, [[(0.7, 0), (0.7, 10), (6.4, 0), (6.4, 10)]]),
    "Q": (7.4, [bowl(3.7, 5, 3.2, 5), [(4.4, 2.2), (6.8, -0.6)]]),
    "S": (6.6, [[(5.9, 8.6), (4.5, 9.9), (2.3, 10), (1.0, 8.8),
                 (1.3, 6.9), (3.0, 5.7), (5.2, 4.4), (5.9, 2.7),
                 (4.7, 0.7), (2.4, 0), (0.7, 1.3)]]),
    "U": (7.2, [[(0.7, 10), (0.7, 2.6), (1.8, 0.5), (3.9, 0),
                 (5.7, 1.1), (6.3, 3.0), (6.3, 10)]]),
    "V": (7.0, [[(0.3, 10), (3.4, 0), (6.5, 10)]]),
    "W": (9.4, [[(0.3, 10), (2.0, 0), (4.0, 7.6), (6.0, 0),
                 (8.4, 10)]]),
    "X": (6.8, [[(0.4, 10), (6.2, 0)], [(6.2, 10), (0.4, 0)]]),
    "Z": (6.6, [[(0.5, 10), (6.0, 10), (0.5, 0), (6.0, 0)]]),
    "T": (6.8, [[(0.3, 10), (6.3, 10)], [(3.3, 10), (3.3, 0)]]),
    "Y": (6.8, [[(0.3, 10), (3.3, 5.2), (6.3, 10)], [(3.3, 5.2), (3.3, 0)]]),
    # digits and punctuation
    "0": (6.6, [bowl(3.3, 5, 2.8, 5)]),
    "1": (5.0, [[(1.4, 8.2), (3.1, 10), (3.1, 0)], [(1.2, 0), (4.6, 0)]]),
    "2": (6.4, [[(1.0, 8.2), (2.2, 9.9), (4.4, 9.8), (5.6, 8.2),
                 (5.2, 6.2), (0.8, 0.2), (5.8, 0.2)]]),
    "3": (6.4, [[(1.0, 8.6), (2.6, 10), (4.6, 9.6), (5.4, 7.8),
                 (4.4, 5.8), (2.8, 5.2)],
                [(2.8, 5.2), (4.6, 4.6), (5.6, 2.6), (4.7, 0.6),
                 (2.4, 0), (0.9, 1.2)]]),
    "4": (6.8, [[(4.4, 0), (4.4, 10), (0.6, 3.2), (6.2, 3.2)]]),
    "5": (6.4, [[(5.6, 10), (1.2, 10), (1.0, 6.0), (3.2, 6.6),
                 (5.2, 5.4), (5.7, 2.8), (4.5, 0.6), (2.2, 0),
                 (0.8, 1.2)]]),
    "6": (6.6, [[(5.4, 8.8), (3.4, 9.9), (1.5, 8.2), (0.8, 5.2),
                 (1.2, 2.2), (3.0, 0.1), (5.0, 0.7), (5.8, 2.8),
                 (4.9, 4.9), (2.9, 5.3), (1.2, 4.2)]]),
    "7": (6.4, [[(0.6, 10), (5.9, 10), (2.8, 0)]]),
    "8": (6.6, [bowl(3.3, 7.4, 2.3, 2.6), bowl(3.3, 2.6, 2.8, 2.6)]),
    "9": (6.6, [[(1.2, 1.2), (3.2, 0.1), (5.1, 1.8), (5.8, 4.8),
                 (5.4, 7.8), (3.6, 9.9), (1.6, 9.3), (0.8, 7.2),
                 (1.7, 5.1), (3.7, 4.7), (5.4, 5.8)]]),
    ".": (3.2, [bowl(1.6, 0.5, 0.5, 0.5)]),
    ",": (3.2, [[(2.0, 0.6), (1.6, -0.9), (0.9, -1.8)]]),
    "?": (6.0, [[(1.0, 8.4), (2.2, 9.9), (4.4, 9.7), (5.4, 8.0),
                 (4.7, 6.2), (3.0, 4.9), (3.0, 3.4)],
                bowl(3.0, 0.5, 0.5, 0.5)]),
    "+": (6.0, [[(3.0, 7.6), (3.0, 1.4)], [(0.4, 4.5), (5.6, 4.5)]]),
    ":": (3.4, [bowl(1.7, 6.2, 0.5, 0.5), bowl(1.7, 0.8, 0.5, 0.5)]),
    "'": (3.0, [[(1.9, 10), (1.3, 7.6)]]),
    "-": (5.0, [[(0.5, 4.2), (4.4, 4.2)]]),
    "%": (9.2, [bowl(2.0, 7.8, 1.7, 2.0), [(7.6, 10), (1.6, 0)],
                bowl(7.2, 2.2, 1.7, 2.0)]),
    " ": (3.6, []),
}

SPACE_ADV = 3.6


def text_width(s, size):
    scale = size / 10.0
    return sum(GLYPHS.get(ch, (SPACE_ADV, []))[0] for ch in s) * scale


def draw_text(cv, s, x, y, size, rgb, weight=0.128):
    """Draw text with its baseline at y; size is cap height in pixels."""
    scale = size / 10.0
    stroke = max(1.1, size * weight)
    cx = x
    for ch in s:
        adv, strokes = GLYPHS.get(ch, (SPACE_ADV, []))
        for stroke_pts in strokes:
            pts = [(cx + px * scale, y - py * scale) for px, py in stroke_pts]
            if len(pts) == 1:
                cv.circle(pts[0][0], pts[0][1], stroke / 2, rgb)
            else:
                cv.polyline(pts, stroke, rgb)
        cx += adv * scale
    return cx - x


def wrap(s, size, max_w):
    lines, cur = [], ""
    for word in s.split():
        trial = word if not cur else cur + " " + word
        if cur and text_width(trial, size) > max_w:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines


# ------------------------------------------------------------------ scene

INK = (28, 28, 30)
GRAY_TEXT = (120, 120, 128)
HAIRLINE = (216, 216, 220)
HEADER_BG = (246, 246, 248)
CHAT_BG = (255, 255, 255)
BUBBLE_IN = (233, 233, 238)
BUBBLE_OUT = (10, 132, 255)
WHITE = (255, 255, 255)
GREEN = (52, 199, 89)
AVATAR_BG = (126, 176, 105)
LOW_BATTERY = (255, 59, 48)


def status_bar(cv, x, y, w, size, ink, battery_frac=0.12):
    """Time on the left; signal, wifi and a low battery on the right."""
    draw_text(cv, "9:41", x + size * 0.9, y + size * 1.05, size, ink,
              weight=0.19)
    right = x + w - size * 0.9
    # battery: outline, nub, red sliver of charge left
    bw, bh = size * 1.55, size * 0.78
    bx, by = right - bw, y + size * 0.32
    cv.rrect(bx, by, bw, bh, bh * 0.32, ink)
    cv.rrect(bx + 1.6, by + 1.6, bw - 3.2, bh - 3.2, bh * 0.24,
             HEADER_BG if ink == INK else WHITE)
    fill = max(2.5, (bw - 5) * battery_frac)
    cv.rrect(bx + 2.5, by + 2.5, fill, bh - 5, 2, LOW_BATTERY)
    cv.rrect(right + 1.5, by + bh * 0.3, 3, bh * 0.4, 1.5, ink)
    # wifi: three arcs and a dot
    wx = bx - size * 0.85
    wy = y + size * 1.02
    for r in (size * 0.30, size * 0.52, size * 0.74):
        pts = [(wx + r * math.cos(math.radians(a)),
                wy - r * math.sin(math.radians(a)))
               for a in range(38, 143, 8)]
        cv.polyline(pts, max(1.6, size * 0.11), ink)
    cv.circle(wx, wy, max(1.4, size * 0.09), ink)
    # signal bars
    sx = wx - size * 1.75
    for i in range(4):
        bh_i = size * (0.28 + 0.17 * i)
        cv.rrect(sx + i * size * 0.30, y + size * 1.08 - bh_i,
                 size * 0.19, bh_i, 1.5, ink)


def bubble(cv, text, y, side, size=27, max_w=392):
    """One chat bubble; returns the y just below it."""
    pad_x, pad_y, line_h = 17, 12, size * 1.34
    lines = wrap(text, size, max_w - 2 * pad_x)
    tw = max(text_width(ln, size) for ln in lines)
    bw = tw + 2 * pad_x
    bh = len(lines) * line_h + 2 * pad_y - size * 0.05
    x = 18 if side == "in" else W - 18 - bw
    bg = BUBBLE_IN if side == "in" else BUBBLE_OUT
    fg = INK if side == "in" else WHITE
    cv.rrect(x, y, bw, bh, 21, bg)
    # little tail at the bottom corner, the way the real app draws it
    if side == "in":
        cv.line(x + 16, y + bh - 9, x + 3, y + bh + 1, 11, bg)
    else:
        cv.line(x + bw - 16, y + bh - 9, x + bw - 3, y + bh + 1, 11, bg)
    ty = y + pad_y + size * 0.98
    for ln in lines:
        draw_text(cv, ln, x + pad_x, ty, size, fg)
        ty += line_h
    return y + bh


def mini_screenshot(cv, x, y, w, h):
    """The picture Mom sent: this very chat, a minute earlier."""
    cv.rrect(x - 3, y - 3, w + 6, h + 6, 20, (198, 198, 204))
    cv.rrect(x, y, w, h, 17, WHITE)
    # mini status bar + header
    cv.rrect(x, y, w, 58, 17, HEADER_BG)
    cv.rect(x, y + 34, w, 24, HEADER_BG)
    status_bar(cv, x + 4, y + 2, w - 8, 15, INK)
    cv.circle(x + 34, y + 44, 13, AVATAR_BG)
    draw_text(cv, "M", x + 27.5, y + 50, 15, WHITE, weight=0.19)
    draw_text(cv, "Mom", x + 54, y + 51, 19, INK, weight=0.18)
    cv.rect(x, y + 58, w, 1.4, HAIRLINE)
    # mini bubbles: her question, the answer she just followed
    size, pad_x, pad_y, line_h = 17.5, 11, 8, 23.5
    cy = y + 72
    for text, side in (("How do I take a screenshot?", "in"),
                       ("Power + volume down, together", "out")):
        lines = wrap(text, size, w - 84)
        tw = max(text_width(ln, size) for ln in lines)
        bw, bh = tw + 2 * pad_x, len(lines) * line_h + 2 * pad_y - 5
        bx = x + 12 if side == "in" else x + w - 12 - bw
        cv.rrect(bx, cy, bw, bh, 14,
                 BUBBLE_IN if side == "in" else BUBBLE_OUT)
        ty = cy + pad_y + size * 0.98
        for ln in lines:
            draw_text(cv, ln, bx + pad_x, ty, size,
                      INK if side == "in" else WHITE)
            ty += line_h
        cy += bh + 10
    # her own composer along the bottom of the captured screen
    bar_y = y + h - 40
    cv.rect(x + 2, bar_y - 7, w - 4, 47, HEADER_BG)
    cv.rrect(x + 14, bar_y, w - 28, 30, 15, (206, 206, 212))
    cv.rrect(x + 15.5, bar_y + 1.5, w - 31, 27, 13.5, WHITE)
    draw_text(cv, "Text Message", x + 30, bar_y + 21, 16, GRAY_TEXT)
    return y + h


def scene():
    cv = Canvas(CW, CH, CHAT_BG)

    # status bar + chat header
    cv.rect(0, 0, W, 122, HEADER_BG)
    status_bar(cv, 6, 8, W - 12, 21, INK)
    cv.polyline([(34, 66), (20, 81), (34, 96)], 4.5, BUBBLE_OUT)
    cv.circle(84, 81, 27, AVATAR_BG)
    draw_text(cv, "M", 71, 93, 30, WHITE, weight=0.19)
    draw_text(cv, "Mom", 124, 84, 31, INK, weight=0.16)
    draw_text(cv, "online", 125, 108, 19, GREEN)
    # video-call icon, top right
    cv.rrect(W - 78, 68, 34, 25, 7, GRAY_TEXT)
    cv.polyline([(W - 42, 74), (W - 26, 65), (W - 26, 96), (W - 42, 87)],
                5, GRAY_TEXT)
    cv.rect(0, 122, W, 1.5, HAIRLINE)

    # date line
    stamp = "Today 9:41 AM"
    draw_text(cv, stamp, (W - text_width(stamp, 18)) / 2, 152, 18, GRAY_TEXT)

    y = 164
    y = bubble(cv, "How do I take a screenshot?", y, "in") + 12
    y = bubble(cv, "Power + volume down, together", y, "out") + 12
    # the screenshot itself, sent as a picture
    y = mini_screenshot(cv, 21, y, 332, 246) + 12
    y = bubble(cv, "Did it work??", y, "in") + 12
    y = bubble(cv, "Mom, that's a screenshot of you asking how to "
                   "screenshot.", y, "out", max_w=446) + 7
    read = "Read 9:41 AM"
    draw_text(cv, read, W - 24 - text_width(read, 16), y + 16, 16, GRAY_TEXT)
    y += 30
    y = bubble(cv, "Oh good. It worked.", y, "in")

    # message composer along the bottom
    bar_y = H - 74
    cv.rect(0, bar_y - 12, W, 86, HEADER_BG)
    cv.rect(0, bar_y - 12, W, 1.5, HAIRLINE)
    cv.circle(38, bar_y + 22, 17, (225, 225, 230))
    cv.line(38, bar_y + 13, 38, bar_y + 31, 3.6, GRAY_TEXT)
    cv.line(29, bar_y + 22, 47, bar_y + 22, 3.6, GRAY_TEXT)
    cv.rrect(66, bar_y, W - 66 - 64, 44, 22, (206, 206, 212))
    cv.rrect(67.5, bar_y + 1.5, W - 66 - 64 - 3, 41, 20.5, WHITE)
    draw_text(cv, "Text Message", 88, bar_y + 31, 22, GRAY_TEXT)
    # microphone glyph
    mx, my = W - 36, bar_y + 22
    cv.rrect(mx - 5, my - 15, 10, 19, 5, GRAY_TEXT)
    pts = [(mx + 10 * math.cos(math.radians(a)),
            my - 2 + 11 * math.sin(math.radians(a)))
           for a in range(15, 166, 10)]
    cv.polyline(pts, 3.2, GRAY_TEXT)
    cv.line(mx, my + 9, mx, my + 16, 3.2, GRAY_TEXT)

    return cv


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "/output/entry.png"
    folder = os.path.dirname(os.path.abspath(out))
    os.makedirs(folder, exist_ok=True)
    cv = scene()
    size = write_png(out, cv.downsample(), W, H)
    print(f"wrote {out}: {W}x{H}, {size} bytes")


if __name__ == "__main__":
    main()
