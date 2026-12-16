#!/usr/bin/env python3
"""Snowman on His First Beach Job: The Melting Ice Cream Seller.

Draws one original 1024x1024 picture with the Python standard library only:
a proud snowman ice-cream seller on his first day at the beach, bravely
grinning (and visibly melting into a puddle) under a blazing summer sun.

The scene is rasterised at 2x supersampling with hand-written shape
primitives, then box-downsampled and written as a PNG to /output/entry.png.
Fully deterministic: no randomness, no network, no third-party packages.
"""

import math
import os
import struct
import zlib

SIZE = 1024          # final image is exactly SIZE x SIZE
SS = 2               # supersampling factor for smooth edges
W = SIZE * SS
H = SIZE * SS

# ---------------------------------------------------------------- palette
NAVY = (38, 52, 84)          # friendly outline colour used everywhere
SKY_TOP = (46, 169, 230)
SKY_LOW = (191, 238, 255)
SEA_TOP = (24, 163, 190)
SEA_LOW = (94, 214, 219)
SAND_TOP = (252, 224, 160)
SAND_LOW = (244, 190, 110)
SUN = (255, 201, 40)
SUN_CORE = (255, 228, 110)
SUN_EDGE = (245, 146, 32)
CORAL = (244, 92, 84)
CORAL_DARK = (214, 62, 66)
CREAM = (255, 246, 224)
MINT = (94, 205, 180)
MINT_DARK = (42, 158, 143)
SNOW = (255, 255, 255)
SNOW_SHADE = (196, 228, 248)
PUDDLE = (140, 216, 244)
PUDDLE_EDGE = (74, 168, 204)
CARROT = (245, 124, 32)
CARROT_DARK = (214, 92, 22)
TWIG = (122, 78, 44)
PINK = (255, 150, 178)
PINK_DEEP = (240, 98, 140)
CHOC = (122, 74, 48)
STRAW = (250, 214, 120)
STRAW_DARK = (226, 178, 80)
GLASS = (205, 240, 250)
RED_TEXT = (214, 52, 60)


def lerp(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    """Tiny RGB rasteriser. All coordinates are in final-image space."""

    def __init__(self):
        self.px = bytearray(W * H * 3)

    # -- low level -----------------------------------------------------
    def span(self, y, x0, x1, colour):
        """Fill device row y from x0 to x1 inclusive."""
        if y < 0 or y >= H:
            return
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        if x1 < x0:
            return
        start = (y * W + x0) * 3
        self.px[start:start + (x1 - x0 + 1) * 3] = bytes(colour) * (x1 - x0 + 1)

    def span_alpha(self, y, x0, x1, colour, alpha):
        if y < 0 or y >= H:
            return
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        inv = 255 - alpha
        for x in range(x0, x1 + 1):
            i = (y * W + x) * 3
            self.px[i] = (colour[0] * alpha + self.px[i] * inv) // 255
            self.px[i + 1] = (colour[1] * alpha + self.px[i + 1] * inv) // 255
            self.px[i + 2] = (colour[2] * alpha + self.px[i + 2] * inv) // 255

    # -- shapes --------------------------------------------------------
    def gradient_rect(self, x, y, w, h, top, bottom):
        x0, x1 = round(x * SS), round((x + w) * SS) - 1
        for row in range(round(h * SS)):
            t = row / max(1, round(h * SS) - 1)
            self.span(round(y * SS) + row, x0, x1, lerp(top, bottom, t))

    def rect(self, x, y, w, h, colour):
        x0, x1 = round(x * SS), round((x + w) * SS) - 1
        for row in range(round(y * SS), round((y + h) * SS)):
            self.span(row, x0, x1, colour)

    def ellipse(self, cx, cy, rx, ry, colour, outline=None, ow=5):
        if outline is not None:
            self.ellipse(cx, cy, rx + ow / 2, ry + ow / 2, outline)
        for row in range(round((cy - ry) * SS), round((cy + ry) * SS) + 1):
            dy = (row / SS - cy) / ry
            if abs(dy) > 1:
                continue
            dx = rx * math.sqrt(1 - dy * dy)
            self.span(row, round((cx - dx) * SS), round((cx + dx) * SS), colour)

    def ellipse_alpha(self, cx, cy, rx, ry, colour, alpha):
        for row in range(round((cy - ry) * SS), round((cy + ry) * SS) + 1):
            dy = (row / SS - cy) / ry
            if abs(dy) > 1:
                continue
            dx = rx * math.sqrt(1 - dy * dy)
            self.span_alpha(row, round((cx - dx) * SS),
                            round((cx + dx) * SS), colour, alpha)

    def rounded_rect(self, x, y, w, h, r, colour, outline=None, ow=5):
        if outline is not None:
            self.rounded_rect(x - ow / 2, y - ow / 2, w + ow, h + ow,
                              r + ow / 2, outline)
        self.rect(x + r, y, w - 2 * r, h, colour)
        self.rect(x, y + r, w, h - 2 * r, colour)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.ellipse(cx, cy, r, r, colour)

    def polygon(self, points, colour, outline=None, ow=5):
        pts = [(px * SS, py * SS) for px, py in points]
        ys = [p[1] for p in pts]
        for row in range(max(0, int(min(ys))), min(H - 1, int(max(ys)) + 1)):
            nodes = []
            for i in range(len(pts)):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % len(pts)]
                if (y1 <= row < y2) or (y2 <= row < y1):
                    nodes.append(x1 + (row - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.span(row, round(nodes[i]), round(nodes[i + 1]), colour)
        if outline is not None:
            self.polyline(points, ow, outline, closed=True)

    def line(self, p1, p2, width, colour):
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        length = math.hypot(dx, dy) or 1
        nx, ny = -dy / length * width / 2, dx / length * width / 2
        self.polygon([(p1[0] + nx, p1[1] + ny), (p2[0] + nx, p2[1] + ny),
                      (p2[0] - nx, p2[1] - ny), (p1[0] - nx, p1[1] - ny)],
                     colour)
        self.ellipse(p1[0], p1[1], width / 2, width / 2, colour)
        self.ellipse(p2[0], p2[1], width / 2, width / 2, colour)

    def polyline(self, points, width, colour, closed=False):
        seq = list(points) + ([points[0]] if closed else [])
        for a, b in zip(seq, seq[1:]):
            self.line(a, b, width, colour)

    def arc(self, cx, cy, rx, ry, start_deg, end_deg, width, colour):
        steps = max(8, int(abs(end_deg - start_deg) / 4))
        pts = []
        for i in range(steps + 1):
            a = math.radians(start_deg + (end_deg - start_deg) * i / steps)
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.polyline(pts, width, colour)

    def blob(self, cx, cy, rx, ry, colour, outline=None, ow=6,
             bulge=0.0, squash=0.0):
        """Organic closed blob: an ellipse whose radius swells on one side."""
        pts = []
        for i in range(72):
            a = 2 * math.pi * i / 72
            swell = 1 + bulge * max(0.0, math.sin(a)) * max(0.0, math.cos(a))
            pts.append((cx + rx * swell * math.cos(a),
                        cy + ry * (1 - squash * max(0.0, math.cos(a))) *
                        math.sin(a)))
        self.polygon(pts, colour, outline=outline, ow=ow)
        return pts

    def teardrop(self, cx, cy, r, colour, outline=None):
        pts = []
        for i in range(40):
            a = 2 * math.pi * i / 40
            stretch = 1 + 0.85 * max(0.0, -math.sin(a)) ** 2
            pts.append((cx + r * math.cos(a) * (1 - 0.35 * max(0.0, -math.sin(a))),
                        cy + r * stretch * math.sin(a)))
        self.polygon(pts, colour, outline=outline, ow=4)

    # -- output --------------------------------------------------------
    def downsample(self):
        out = bytearray(SIZE * SIZE * 3)
        src = self.px
        for y in range(SIZE):
            row0 = (2 * y) * W * 3
            row1 = (2 * y + 1) * W * 3
            dst = y * SIZE * 3
            for x in range(SIZE):
                i0 = row0 + 6 * x
                i1 = row1 + 6 * x
                j = dst + 3 * x
                out[j] = (src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3]) >> 2
                out[j + 1] = (src[i0 + 1] + src[i0 + 4] +
                              src[i1 + 1] + src[i1 + 4]) >> 2
                out[j + 2] = (src[i0 + 2] + src[i0 + 5] +
                              src[i1 + 2] + src[i1 + 5]) >> 2
        return out


def write_png(path, rgb):
    def chunk(tag, data):
        body = tag + data
        return (struct.pack(">I", len(data)) + body +
                struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    raw = bytearray()
    stride = SIZE * 3
    for y in range(SIZE):
        raw.append(0)  # filter type: none
        raw += rgb[y * stride:(y + 1) * stride]
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(png)


# ------------------------------------------------------------------- text
# Tiny hand-lettered stroke font for the "DAY 1!" sign (unit grid 0..1).
GLYPHS = {
    "D": [[(0, 0), (0, 1)], [(0, 0), (0.55, 0), (0.9, 0.25), (0.9, 0.75),
                             (0.55, 1), (0, 1)]],
    "A": [[(0, 1), (0.5, 0), (1, 1)], [(0.24, 0.62), (0.76, 0.62)]],
    "Y": [[(0, 0), (0.5, 0.45), (1, 0)], [(0.5, 0.45), (0.5, 1)]],
    "1": [[(0.25, 0.25), (0.55, 0), (0.55, 1)], [(0.25, 1), (0.85, 1)]],
    "!": [[(0.5, 0), (0.5, 0.68)]],
}


def draw_text(c, text, x, y, height, colour, width=10):
    """Draw text with its top-left at (x, y); returns the width used."""
    advance = height * 0.78
    cursor = x
    for ch in text:
        if ch == " ":
            cursor += advance * 0.7
            continue
        for stroke in GLYPHS[ch]:
            pts = [(cursor + gx * height * 0.62, y + gy * height)
                   for gx, gy in stroke]
            c.polyline(pts, width, colour)
        if ch == "!":
            c.ellipse(cursor + height * 0.31, y + height * 0.94,
                      width * 0.62, width * 0.62, colour)
        cursor += advance
    return cursor - x


# ------------------------------------------------------------------ scene
def draw_background(c):
    c.gradient_rect(0, 0, SIZE, 560, SKY_TOP, SKY_LOW)
    c.gradient_rect(0, 505, SIZE, 175, SEA_TOP, SEA_LOW)
    c.gradient_rect(0, 665, SIZE, SIZE - 665, SAND_TOP, SAND_LOW)

    # Blazing sun, top right, with chunky rays and a smug little grin.
    sx, sy = 882, 138
    for i in range(12):
        a = 2 * math.pi * i / 12 + 0.13
        inner, outer = 96, 140 if i % 2 == 0 else 122
        c.line((sx + inner * math.cos(a), sy + inner * math.sin(a)),
               (sx + outer * math.cos(a), sy + outer * math.sin(a)),
               17, SUN_EDGE)
    c.ellipse(sx, sy, 88, 88, SUN, outline=SUN_EDGE, ow=6)
    c.ellipse(sx - 14, sy - 16, 58, 58, SUN_CORE)
    c.arc(sx - 34, sy - 12, 15, 12, 200, 340, 7, NAVY)   # happy closed eyes
    c.arc(sx + 34, sy - 12, 15, 12, 200, 340, 7, NAVY)
    c.arc(sx, sy + 12, 30, 24, 25, 155, 7, NAVY)          # grin
    c.ellipse_alpha(sx - 52, sy + 22, 15, 10, PINK_DEEP, 120)
    c.ellipse_alpha(sx + 52, sy + 22, 15, 10, PINK_DEEP, 120)

    # Puffy clouds.
    for cx, cy, s in ((150, 118, 1.0), (430, 78, 0.72), (640, 150, 0.55)):
        for dx, dy, r in ((-58, 12, 40), (0, -14, 54), (58, 10, 44),
                          (24, 20, 42), (-26, 22, 40)):
            c.ellipse(cx + dx * s, cy + dy * s, r * s, r * 0.72 * s, SNOW)
        c.ellipse(cx, cy + 30 * s, 92 * s, 20 * s, SNOW)

    # Seagulls: simple double arcs.
    for gx, gy, s in ((268, 205, 1.0), (352, 160, 0.7), (700, 92, 0.8)):
        c.arc(gx - 20 * s, gy, 22 * s, 13 * s, 200, 345, 5, NAVY)
        c.arc(gx + 20 * s, gy, 22 * s, 13 * s, 195, 340, 5, NAVY)

    # Distant sailboat on the sea.
    c.polygon([(38, 548), (92, 548), (80, 566), (50, 566)], CORAL,
              outline=NAVY, ow=4)
    c.line((65, 548), (65, 492), 5, NAVY)
    c.polygon([(69, 496), (69, 542), (98, 542)], SNOW, outline=NAVY, ow=4)
    c.polygon([(61, 504), (61, 542), (38, 542)], CREAM, outline=NAVY, ow=4)

    # Sea sparkle and wave crests.
    for wx, wy, wl in ((60, 600, 70), (210, 632, 90), (470, 596, 76),
                       (640, 640, 96), (850, 606, 80), (940, 648, 60),
                       (330, 578, 56), (760, 566, 64)):
        c.arc(wx, wy, wl / 2, 11, 195, 345, 6, SNOW)
    c.rect(0, 502, SIZE, 5, SNOW)

    # Foamy shoreline.
    foam = [(x, 668 + 13 * math.sin(x / 95.0)) for x in range(-20, 1050, 26)]
    c.polygon(foam + [(1044, 700), (-20, 700)], SNOW)
    foam2 = [(x, 694 + 10 * math.sin(x / 80.0 + 1.4))
             for x in range(-20, 1050, 26)]
    c.polyline(foam2, 7, SNOW)

    # Sand speckles (deterministic pattern, no randomness).
    for i in range(90):
        x = (i * 173 + 41) % 1000 + 12
        y = 720 + (i * 97 + 23) % 280
        c.ellipse(x, y, 4, 2.6, (232, 172, 92))


def draw_cart(c):
    """Ice-cream cart on the right, striped awning, tubs, DAY 1! sign."""
    c.ellipse_alpha(762, 934, 215, 26, (190, 130, 70), 110)  # ground shadow
    # Awning poles.
    c.line((612, 392), (612, 640), 11, TWIG)
    c.line((912, 392), (912, 640), 11, TWIG)

    # Striped awning with scalloped edge.
    top_y, bot_y, left, right = 302, 398, 566, 958
    stripes = 8
    for i in range(stripes):
        x0 = left + (right - left) * i / stripes
        x1 = left + (right - left) * (i + 1) / stripes
        colour = CORAL if i % 2 == 0 else CREAM
        c.rect(x0, top_y, x1 - x0, bot_y - top_y, colour)
        c.ellipse((x0 + x1) / 2, bot_y, (x1 - x0) / 2, 21, colour)
    c.polyline([(left, top_y), (right, top_y), (right, bot_y),
                (left, bot_y)], 6, NAVY, closed=True)
    for i in range(stripes):
        x0 = left + (right - left) * i / stripes
        x1 = left + (right - left) * (i + 1) / stripes
        c.arc((x0 + x1) / 2, bot_y, (x1 - x0) / 2, 21, 8, 172, 5, NAVY)

    # Stack of spare cones on the counter.
    for k in range(3):
        bx = 876 + k * 3
        by = 552 - k * 18
        c.polygon([(bx - 25, by), (bx + 25, by), (bx, by + 58)],
                  (232, 168, 92), outline=NAVY, ow=4)

    # Cart body, counter and glass display of flavour tubs.
    c.rounded_rect(586, 628, 352, 224, 26, MINT, outline=NAVY, ow=6)
    c.rounded_rect(572, 600, 380, 42, 16, CREAM, outline=NAVY, ow=6)
    c.rounded_rect(614, 658, 296, 92, 18, GLASS, outline=NAVY, ow=5)
    for tx, flavour in ((668, PINK), (762, (168, 230, 178)), (856, CHOC)):
        c.ellipse(tx, 712, 40, 26, flavour, outline=NAVY, ow=4)
        c.ellipse(tx - 13, 700, 13, 9, SNOW)
        c.rounded_rect(tx - 34, 720, 68, 22, 6, (176, 196, 214),
                       outline=NAVY, ow=4)
    c.line((636, 742), (700, 666), 9, SNOW)      # glass shine
    c.line((716, 742), (762, 684), 7, SNOW)

    # The sign that lands the joke: it is his first day.
    c.rounded_rect(646, 762, 232, 76, 14, CREAM, outline=CORAL_DARK, ow=6)
    draw_text(c, "DAY 1!", 678, 778, 46, RED_TEXT, width=11)

    # Handle, legs and big spoked wheels.
    c.line((586, 700), (540, 742), 12, TWIG)
    c.line((540, 742), (540, 786), 12, TWIG)
    for wx in (664, 862):
        c.ellipse(wx, 884, 46, 46, TWIG, outline=NAVY, ow=6)
        c.ellipse(wx, 884, 34, 34, CREAM)
        for i in range(6):
            a = math.pi * i / 3 + 0.3
            c.line((wx, 884), (wx + 32 * math.cos(a), 884 + 32 * math.sin(a)),
                   6, TWIG)
        c.ellipse(wx, 884, 11, 11, CORAL, outline=NAVY, ow=4)


def draw_cone(c, cx, cy, scale=1.0):
    """A melting ice-cream cone held up proudly."""
    tip = (cx + 6 * scale, cy + 118 * scale)
    c.polygon([(cx - 44 * scale, cy), (cx + 48 * scale, cy), tip],
              (232, 168, 92), outline=NAVY, ow=5)
    for t in (0.28, 0.52, 0.76):                     # waffle cross-hatch
        y = cy + 118 * scale * t
        half = 46 * scale * (1 - t)
        c.line((cx - half, y), (cx + half + 6 * scale * t, y), 4,
               (196, 128, 62))
    c.line((cx - 30 * scale, cy + 6), (cx + 4 * scale, cy + 108 * scale), 4,
           (196, 128, 62))
    c.line((cx + 32 * scale, cy + 6), (cx + 8 * scale, cy + 108 * scale), 4,
           (196, 128, 62))
    # Two scoops, already surrendering to the heat.
    c.ellipse(cx - 6 * scale, cy - 26 * scale, 52 * scale, 44 * scale,
              (168, 230, 178), outline=NAVY, ow=5)
    c.ellipse(cx + 2 * scale, cy - 78 * scale, 46 * scale, 42 * scale,
              PINK, outline=NAVY, ow=5)
    c.ellipse(cx - 16 * scale, cy - 94 * scale, 15 * scale, 10 * scale, SNOW)
    for dx, length in ((-38, 44), (6, 62), (40, 36)):  # drips down the cone
        x = cx + dx * scale
        c.line((x, cy - 16 * scale), (x, cy + length * scale),
               13 * scale, PINK if dx != 6 else (168, 230, 178))
        c.ellipse(x, cy + (length + 8) * scale, 9 * scale, 12 * scale,
                  PINK if dx != 6 else (168, 230, 178))
    c.ellipse(cx + 4 * scale, cy - 126 * scale, 15 * scale, 15 * scale,
              CORAL_DARK, outline=NAVY, ow=4)          # cherry on top
    c.arc(cx + 12 * scale, cy - 140 * scale, 13 * scale, 12 * scale,
          250, 360, 4, TWIG)


def draw_snowman(c):
    cx = 348
    # Melt puddle first: he is quite literally becoming part of the beach.
    c.ellipse(cx + 6, 892, 292, 60, PUDDLE, outline=PUDDLE_EDGE, ow=6)
    c.ellipse(cx - 40, 884, 205, 40, (184, 232, 250))
    c.arc(cx - 150, 900, 74, 17, 15, 165, 5, SNOW)
    c.arc(cx + 150, 906, 58, 14, 15, 165, 5, SNOW)
    for dx, r in ((-268, 26), (272, 30), (-196, 18), (208, 16)):
        c.ellipse(cx + dx, 912, r, r * 0.42, PUDDLE, outline=PUDDLE_EDGE, ow=4)

    # Waving twig arm (behind the body) with twiggy fingers.
    c.line((196, 612), (104, 508), 15, TWIG)
    for fx, fy in ((72, 462), (104, 448), (136, 466)):
        c.line((104, 508), (fx, fy), 9, TWIG)

    # Slumping body: bulging and sagging on the sunny side.
    c.blob(cx, 648, 186, 208, SNOW, outline=NAVY, ow=6, bulge=0.16)
    c.ellipse_alpha(cx + 92, 716, 82, 128, SNOW_SHADE, 130)
    c.ellipse_alpha(cx - 96, 560, 52, 84, (230, 246, 255), 150)
    # Melt streaks running down his sides, clear of the apron.
    for dx, top, length in ((-152, 628, 128), (158, 600, 142)):
        c.line((cx + dx, top), (cx + dx - 8, top + length), 15, PUDDLE)
        c.ellipse(cx + dx - 8, top + length + 10, 11, 15, PUDDLE)

    # Seller's apron: shoulder straps, soft curved sides, stripes, pocket.
    c.line((cx - 58, 566), (cx - 88, 634), 17, MINT_DARK)
    c.line((cx + 58, 566), (cx + 88, 634), 17, MINT_DARK)
    apron = [(cx - 92, 626), (cx + 92, 626), (cx + 122, 706),
             (cx + 134, 812), (cx + 112, 830), (cx - 112, 830),
             (cx - 134, 812), (cx - 122, 706)]
    c.polygon(apron, CREAM)
    for i, dx in enumerate(range(-84, 85, 32)):
        if i % 2 == 0:
            c.polygon([(cx + dx, 630), (cx + dx + 16, 630),
                       (cx + dx + 24, 826), (cx + dx - 8, 826)], MINT)
    c.polyline(apron, 6, NAVY, closed=True)
    c.line((cx - 120, 700), (cx + 120, 700), 7, MINT_DARK)  # waist tie
    c.rounded_rect(cx - 46, 736, 92, 62, 10, SNOW, outline=NAVY, ow=5)
    c.ellipse(cx, 766, 17, 15, PINK, outline=NAVY, ow=4)      # pocket scoop
    c.polygon([(cx - 13, 776), (cx + 13, 776), (cx, 800)],
              (232, 168, 92), outline=NAVY, ow=4)
    c.rounded_rect(cx + 30, 648, 56, 34, 7, SUN, outline=NAVY, ow=4)
    c.ellipse(cx + 45, 665, 7, 7, NAVY)
    c.line((cx + 58, 658), (cx + 78, 658), 5, NAVY)
    c.line((cx + 58, 672), (cx + 74, 672), 5, NAVY)
    # Bow tie above the apron: dressed for his first shift.
    c.polygon([(cx, 578), (cx - 52, 552), (cx - 52, 604)], CORAL,
              outline=NAVY, ow=5)
    c.polygon([(cx, 578), (cx + 52, 552), (cx + 52, 604)], CORAL,
              outline=NAVY, ow=5)
    c.ellipse(cx, 578, 15, 15, CORAL_DARK, outline=NAVY, ow=4)

    # Head, slightly squashed on the side facing the sun.
    hx, hy = cx - 4, 392
    c.blob(hx, hy, 138, 130, SNOW, outline=NAVY, ow=6, squash=0.10)
    c.ellipse_alpha(hx + 72, hy + 44, 52, 66, SNOW_SHADE, 120)
    # A drip escaping from under his hat, and one off his jaw.
    c.line((hx - 118, hy - 30), (hx - 124, hy + 52), 16, PUDDLE)
    c.ellipse(hx - 124, hy + 64, 12, 16, PUDDLE)
    c.line((hx + 96, hy + 78), (hx + 100, hy + 124), 13, PUDDLE)
    c.ellipse(hx + 100, hy + 136, 10, 14, PUDDLE)

    # Straw boater hat, tilted at a jaunty first-day angle.
    tilt = -0.14
    def rot(px, py):
        return (hx + px * math.cos(tilt) - py * math.sin(tilt),
                hy - 104 + px * math.sin(tilt) + py * math.cos(tilt))
    brim = [rot(150 * math.cos(a), 30 * math.sin(a))
            for a in (2 * math.pi * i / 48 for i in range(48))]
    c.polygon(brim, STRAW, outline=NAVY, ow=5)
    crown = [rot(-88, 6), rot(-80, -62), rot(-40, -84), rot(40, -84),
             rot(80, -62), rot(88, 6)]
    c.polygon(crown, STRAW, outline=NAVY, ow=5)
    band = [rot(-86, -8), rot(86, -8), rot(88, 6), rot(-88, 6)]
    c.polygon(band, CORAL)
    c.polyline(brim, 5, NAVY, closed=True)

    # Face: one brave open eye, one wink, raised brows, big grin.
    c.arc(hx - 58, hy - 52, 26, 15, 205, 330, 7, NAVY)        # brows
    c.arc(hx + 52, hy - 58, 26, 15, 210, 335, 7, NAVY)
    c.ellipse(hx - 56, hy - 18, 13, 17, NAVY)                 # open eye
    c.ellipse(hx - 60, hy - 25, 4.5, 6, SNOW)
    c.arc(hx + 54, hy - 22, 20, 13, 15, 165, 8, NAVY)         # wink
    c.ellipse_alpha(hx - 92, hy + 42, 24, 15, PINK_DEEP, 140)  # cheeks
    c.ellipse_alpha(hx + 88, hy + 36, 24, 15, PINK_DEEP, 140)
    # Drooping carrot nose: even the carrot is wilting.
    c.polygon([(hx - 6, hy + 2), (hx + 118, hy + 52), (hx + 128, hy + 66),
               (hx + 8, hy + 34)], CARROT, outline=NAVY, ow=5)
    for t in (0.35, 0.58, 0.8):
        x = hx + 118 * t
        y = hy + 4 + 56 * t
        c.line((x, y), (x + 4, y + 17 - 10 * t), 5, CARROT_DARK)
    # Open grin with tongue, pretending everything is fine.
    mouth = [(hx - 62 + 124 * i / 24,
              hy + 58 + 40 * math.sin(math.pi * i / 24)) for i in range(25)]
    c.polygon(mouth + [(hx + 62, hy + 58)], (146, 52, 62), outline=NAVY, ow=5)
    c.ellipse(hx + 6, hy + 88, 30, 13, PINK)
    c.polygon([(hx - 40, hy + 58), (hx + 40, hy + 58), (hx + 34, hy + 74),
               (hx - 34, hy + 74)], SNOW)                     # teeth

    # Sweat drops flying off: the heat is winning, the grin says otherwise.
    for dx, dy, r in ((-168, -66, 17), (-150, 26, 13), (162, -96, 15),
                      (178, -8, 12), (-104, -140, 12)):
        c.teardrop(hx + dx, hy + dy, r, (96, 196, 240), outline=PUDDLE_EDGE)
        c.ellipse(hx + dx - r * 0.35, hy + dy + r * 0.3, r * 0.28,
                  r * 0.36, SNOW)

    # Arm holding the cone out to the next customer, twig fingers wrapped
    # across the waffle so the grip reads clearly.
    c.line((cx + 150, 622), (548, 534), 15, TWIG)
    draw_cone(c, 558, 448)
    c.line((520, 512), (566, 526), 9, TWIG)
    c.line((524, 540), (562, 550), 9, TWIG)
    c.line((548, 534), (520, 512), 9, TWIG)


def draw_foreground(c):
    # Starfish, bottom left.
    sx, sy = 112, 928
    pts = []
    for i in range(10):
        a = -math.pi / 2 + math.pi * i / 5
        r = 52 if i % 2 == 0 else 24
        pts.append((sx + r * math.cos(a), sy + r * 0.82 * math.sin(a)))
    c.polygon(pts, (250, 150, 80), outline=NAVY, ow=5)
    for dx, dy in ((0, -30), (-30, 12), (30, 12), (-14, 30), (16, 30)):
        c.ellipse(sx + dx, sy + dy, 5, 5, CORAL_DARK)
    c.ellipse(sx - 11, sy - 4, 5.5, 7, NAVY)
    c.ellipse(sx + 11, sy - 4, 5.5, 7, NAVY)
    c.arc(sx, sy + 6, 11, 8, 20, 160, 4, NAVY)

    # Shell near the puddle.
    c.arc(648, 958, 34, 26, 180, 360, 26, PINK)
    for a in (205, 240, 270, 300, 335):
        rad = math.radians(a)
        c.line((648, 958), (648 + 32 * math.cos(rad), 958 + 24 * math.sin(rad)),
               4, PINK_DEEP)

    # A small crab applauding the new hire, bottom right.
    kx, ky = 928, 958
    c.ellipse(kx, ky, 40, 27, CORAL, outline=NAVY, ow=5)
    for side in (-1, 1):
        c.line((kx + side * 34, ky + 8), (kx + side * 62, ky + 26), 9, CORAL)
        c.line((kx + side * 36, ky - 4), (kx + side * 66, ky - 26), 10, CORAL)
        c.ellipse(kx + side * 72, ky - 36, 17, 14, CORAL, outline=NAVY, ow=4)
        c.line((kx + side * 12, ky - 24), (kx + side * 14, ky - 44), 6, CORAL)
        c.ellipse(kx + side * 14, ky - 50, 9, 9, SNOW, outline=NAVY, ow=3)
        c.ellipse(kx + side * 14, ky - 50, 4, 4, NAVY)
    c.arc(kx, ky + 2, 15, 10, 20, 160, 5, NAVY)


def main():
    c = Canvas()
    draw_background(c)
    draw_cart(c)
    draw_snowman(c)
    draw_foreground(c)
    path = os.environ.get("ENTRY_OUTPUT", "/output/entry.png")
    write_png(path, c.downsample())
    print(f"wrote {path} ({SIZE}x{SIZE})")


if __name__ == "__main__":
    main()
