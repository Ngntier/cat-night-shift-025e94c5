#!/usr/bin/env python3
"""A tired cat cashier working the 3 a.m. convenience-store shift.

Pure standard library. The scene is drawn with simple shaded shapes on a
supersampled canvas, box-downsampled for smooth edges, and written as a
deterministic 1024x1024 PNG.
"""

import math
import os
import struct
import zlib

SIZE = 1024
SS = 2
W = SIZE * SS

# Palette: deep night blues against warm store light and ginger fur.
INK = (38, 43, 54)
WALL_TOP = (24, 42, 66)
WALL_BOT = (35, 74, 88)
TEAL = (18, 143, 133)
TEAL_DARK = (13, 94, 94)
TEAL_DEEP = (10, 64, 72)
CREAM = (255, 241, 214)
PAPER = (250, 248, 240)
ORANGE = (242, 165, 65)
ORANGE_DARK = (217, 124, 38)
FUR_LINE = (146, 82, 34)
PINK = (242, 139, 168)
RED = (226, 72, 72)
YELLOW = (250, 199, 84)
MINT = (190, 242, 220)
GLASS = (168, 216, 226)
GREY = (150, 160, 168)
PRODUCTS = [
    (226, 72, 72), (250, 199, 84), (84, 190, 120), (84, 150, 230),
    (170, 110, 220), (245, 130, 90), (70, 200, 200), (240, 110, 160),
]


def mix(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    def __init__(self):
        self.buf = bytearray(W * W * 3)

    def span(self, y, x0, x1, color, alpha=255):
        if y < 0 or y >= W:
            return
        x0 = max(0, int(x0))
        x1 = min(W - 1, int(x1))
        if x1 < x0:
            return
        base = (y * W + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 255:
            self.buf[base:base + n * 3] = bytes(color) * n
        else:
            inv = 255 - alpha
            for i in range(base, base + n * 3, 3):
                self.buf[i] = (color[0] * alpha + self.buf[i] * inv) // 255
                self.buf[i + 1] = (color[1] * alpha + self.buf[i + 1] * inv) // 255
                self.buf[i + 2] = (color[2] * alpha + self.buf[i + 2] * inv) // 255

    def rect(self, x, y, w, h, color, alpha=255):
        for yy in range(int(y * SS), int((y + h) * SS)):
            self.span(yy, x * SS, (x + w) * SS - 1, color, alpha)

    def rrect(self, x, y, w, h, r, color, alpha=255):
        r = min(r, w / 2, h / 2)
        for yy in range(int(y * SS), int((y + h) * SS)):
            cy = yy / SS
            if cy < y + r:
                dy = (y + r) - cy
            elif cy > y + h - r:
                dy = cy - (y + h - r)
            else:
                dy = 0
            inset = r - math.sqrt(max(0.0, r * r - dy * dy)) if dy else 0
            self.span(yy, (x + inset) * SS, (x + w - inset) * SS - 1, color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=255):
        for yy in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
            t = (yy / SS - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self.span(yy, (cx - dx) * SS, (cx + dx) * SS - 1, color, alpha)

    def poly(self, points, color, alpha=255):
        ys = [p[1] for p in points]
        for yy in range(int(min(ys) * SS), int(max(ys) * SS) + 1):
            cy = yy / SS
            xs = []
            for i in range(len(points)):
                x1, y1 = points[i]
                x2, y2 = points[(i + 1) % len(points)]
                if (y1 <= cy < y2) or (y2 <= cy < y1):
                    xs.append(x1 + (cy - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(yy, xs[i] * SS, xs[i + 1] * SS - 1, color, alpha)

    def capsule(self, x1, y1, x2, y2, width, color, alpha=255):
        r = width / 2
        lo_x, hi_x = min(x1, x2) - r, max(x1, x2) + r
        lo_y, hi_y = min(y1, y2) - r, max(y1, y2) + r
        vx, vy = x2 - x1, y2 - y1
        length2 = vx * vx + vy * vy or 1
        for yy in range(int(lo_y * SS), int(hi_y * SS) + 1):
            cy = yy / SS
            for xx in range(int(lo_x * SS), int(hi_x * SS) + 1):
                cx = xx / SS
                t = max(0.0, min(1.0, ((cx - x1) * vx + (cy - y1) * vy) / length2))
                dx = cx - (x1 + t * vx)
                dy = cy - (y1 + t * vy)
                if dx * dx + dy * dy <= r * r:
                    self.span(yy, xx, xx, color, alpha)

    def arc(self, cx, cy, radius, width, start, end, color, alpha=255):
        r_out = radius + width / 2
        for yy in range(int((cy - r_out) * SS), int((cy + r_out) * SS) + 1):
            for xx in range(int((cx - r_out) * SS), int((cx + r_out) * SS) + 1):
                dx = xx / SS - cx
                dy = yy / SS - cy
                dist = math.hypot(dx, dy)
                if abs(dist - radius) > width / 2:
                    continue
                ang = math.degrees(math.atan2(dy, dx)) % 360
                lo, hi = start % 360, end % 360
                inside = lo <= ang <= hi if lo <= hi else ang >= lo or ang <= hi
                if inside:
                    self.span(yy, xx, xx, color, alpha)

    def chain(self, points, width, color, alpha=255):
        for i in range(len(points) - 1):
            self.capsule(points[i][0], points[i][1],
                         points[i + 1][0], points[i + 1][1], width, color, alpha)


def outlined_ellipse(c, cx, cy, rx, ry, fill, line=INK, grow=7):
    c.ellipse(cx, cy, rx + grow, ry + grow, line)
    c.ellipse(cx, cy, rx, ry, fill)


def outlined_rrect(c, x, y, w, h, r, fill, line=INK, grow=6):
    c.rrect(x - grow, y - grow, w + 2 * grow, h + 2 * grow, r + grow, line)
    c.rrect(x, y, w, h, r, fill)


def draw_background(c):
    for y in range(SIZE):
        c.rect(0, y, SIZE, 1, mix(WALL_TOP, WALL_BOT, y / SIZE))
    # Storefront stripe band across the top.
    c.rect(0, 0, SIZE, 54, TEAL)
    c.rect(0, 54, SIZE, 14, CREAM)
    c.rect(0, 68, SIZE, 10, ORANGE)
    # Fluorescent tubes and their soft glow.
    for x in (110, 650):
        c.ellipse(x + 132, 128, 190, 62, (255, 240, 190), 42)
        outlined_rrect(c, x, 96, 264, 26, 13, PAPER, TEAL_DEEP, 5)
        c.rect(x + 18, 106, 228, 6, YELLOW)
    # Night window behind the cat: dark panes, moon and stars at the edges.
    outlined_rrect(c, 292, 118, 440, 470, 26, (18, 34, 64), TEAL_DEEP, 8)
    for sx, sy, sr in [(330, 170, 5), (700, 160, 6), (672, 250, 4),
                       (340, 300, 4), (712, 350, 5), (318, 430, 4)]:
        c.ellipse(sx, sy, sr, sr, (255, 246, 200))
    # Small crescents in the window corners keep the night cue visible
    # clear of the cat's ears and cap.
    for mx, my in [(330, 150), (694, 150)]:
        c.ellipse(mx, my, 17, 17, YELLOW)
        c.ellipse(mx + 9, my - 5, 14, 14, (18, 34, 64))


def draw_fridge(c):
    outlined_rrect(c, 42, 150, 212, 548, 20, (214, 238, 242), TEAL_DEEP, 8)
    c.rrect(62, 172, 172, 486, 12, GLASS)
    for row in range(4):
        y = 196 + row * 118
        for i in range(4):
            x = 78 + i * 42
            col = PRODUCTS[(row * 4 + i) % len(PRODUCTS)]
            c.rrect(x + 9, y, 16, 18, 5, col)          # bottle neck
            c.rrect(x, y + 16, 34, 74, 10, col)        # bottle body
            c.rect(x + 4, y + 42, 26, 20, PAPER)       # label
        c.rect(62, y + 94, 172, 10, TEAL_DARK)         # shelf
    c.rect(62, 172, 46, 486, (255, 255, 255), 46)      # glass shine
    c.rrect(238, 360, 10, 130, 5, GREY)                # handle


def draw_shelves(c):
    outlined_rrect(c, 772, 150, 212, 548, 20, (245, 231, 205), TEAL_DEEP, 8)
    for row in range(4):
        y = 182 + row * 122
        for i in range(3):
            x = 792 + i * 62
            col = PRODUCTS[(row * 3 + i + 3) % len(PRODUCTS)]
            c.rrect(x, y, 50, 82, 8, col)              # snack packet
            c.rect(x + 6, y + 12, 38, 10, PAPER)
            c.ellipse(x + 25, y + 52, 14, 14, PAPER)
            c.ellipse(x + 25, y + 52, 8, 8, col)
        c.rect(780, y + 88, 196, 12, TEAL_DARK)


def draw_cat_body(c):
    # Uniform vest over a cream chest.
    c.poly([(372, 730), (392, 548), (632, 548), (652, 730)], TEAL_DEEP)
    c.poly([(384, 730), (402, 560), (622, 560), (640, 730)], TEAL)
    c.poly([(452, 560), (572, 560), (512, 690)], CREAM)
    c.capsule(452, 560, 512, 690, 10, TEAL_DEEP)
    c.capsule(572, 560, 512, 690, 10, TEAL_DEEP)
    for y in (612, 656, 700):
        c.ellipse(512, y, 9, 9, YELLOW)
    # Name tag with a tiny paw print: the uniform detail.
    outlined_rrect(c, 404, 612, 74, 44, 9, PAPER, TEAL_DEEP, 4)
    c.ellipse(441, 640, 11, 9, PINK)
    for dx, dy in [(-16, -12), (-6, -17), (6, -17), (16, -12)]:
        c.ellipse(441 + dx, 640 + dy, 5, 6, PINK)
    # Pocket with a pen.
    c.rrect(566, 632, 58, 48, 8, TEAL_DARK)
    c.capsule(600, 638, 612, 606, 11, RED)


def draw_cat_head(c):
    # Ears first, so the cap can sit between them.
    for pts, inner in [
        ([(338, 322), (356, 146), (478, 238)], [(372, 292), (380, 196), (446, 246)]),
        ([(686, 322), (668, 146), (546, 238)], [(652, 292), (644, 196), (578, 246)]),
    ]:
        cx = sum(p[0] for p in pts) / 3
        cy = sum(p[1] for p in pts) / 3
        big = [(cx + (x - cx) * 1.07, cy + (y - cy) * 1.07) for x, y in pts]
        c.poly(big, FUR_LINE)
        c.poly(pts, ORANGE)
        c.poly(inner, PINK)
    outlined_ellipse(c, 512, 392, 224, 196, ORANGE, FUR_LINE, 8)
    # Warm light pooling on the forehead.
    c.ellipse(512, 300, 170, 96, (255, 226, 160), 60)
    # Cheek stripes.
    for x1, y1, x2, y2 in [(318, 420, 372, 432), (326, 466, 378, 468),
                           (706, 420, 652, 432), (698, 466, 646, 468)]:
        c.capsule(x1, y1, x2, y2, 13, ORANGE_DARK)
    # Cream muzzle.
    c.ellipse(512, 478, 128, 82, CREAM)
    # Tiny tilted uniform cap.
    c.ellipse(512, 222, 104, 54, TEAL_DEEP)
    c.ellipse(512, 214, 96, 48, TEAL)
    c.ellipse(512, 248, 128, 24, TEAL_DEEP)
    c.ellipse(512, 172, 14, 11, YELLOW)
    # Crescent badge on the cap: night-shift insignia.
    c.ellipse(506, 214, 16, 16, YELLOW)
    c.ellipse(515, 208, 13, 13, TEAL)
    # Forehead stripes peeking under the cap.
    for x in (462, 512, 562):
        c.capsule(x, 282, x, 322, 14, ORANGE_DARK)
    # Half-lidded, seen-it-all eyes glancing toward the scanner.
    for cx in (428, 596):
        outlined_ellipse(c, cx, 402, 43, 49, PAPER, FUR_LINE, 5)
        c.ellipse(cx + 13, 414, 23, 30, (196, 124, 42))
        c.ellipse(cx + 15, 414, 9, 21, INK)
        c.ellipse(cx + 7, 400, 7, 7, PAPER)
        c.rect(cx - 50, 344, 100, 42, ORANGE)          # heavy eyelid
        c.capsule(cx - 46, 388, cx + 46, 392, 10, FUR_LINE)
        c.arc(cx, 438, 34, 7, 25, 155, ORANGE_DARK)    # eye bag
    # Flat, unimpressed brows.
    c.capsule(382, 356, 466, 348, 13, FUR_LINE)
    c.capsule(642, 356, 558, 348, 13, FUR_LINE)
    # Nose and deadpan mouth.
    c.poly([(490, 452), (534, 452), (512, 478)], PINK)
    c.capsule(512, 478, 512, 494, 7, FUR_LINE)
    c.capsule(478, 502, 546, 500, 9, FUR_LINE)
    # Blush and whiskers.
    c.ellipse(366, 486, 34, 18, PINK, 110)
    c.ellipse(658, 486, 34, 18, PINK, 110)
    for x1, y1, x2, y2 in [(392, 470, 282, 448), (392, 492, 288, 500),
                           (632, 470, 742, 448), (632, 492, 736, 500)]:
        c.capsule(x1, y1, x2, y2, 6, (255, 250, 235))


def draw_counter(c):
    # Front panel, then the pale worktop the cat leans over.
    for y in range(736, SIZE):
        c.rect(0, y, SIZE, 1, mix(TEAL, TEAL_DEEP, (y - 736) / 288))
    for x in (170, 362, 554, 746):
        c.rect(x, 770, 10, 220, TEAL_DEEP, 130)
    # Faint paw emblem on the counter front, like a shop logo without words.
    c.ellipse(430, 898, 62, 48, CREAM, 40)
    for dx, dy in [(-78, -52), (-28, -74), (28, -74), (78, -52)]:
        c.ellipse(430 + dx, 898 + dy, 24, 30, CREAM, 40)
    c.rect(0, 990, SIZE, 34, TEAL_DEEP, 120)
    c.rect(0, 736, SIZE, 16, ORANGE)
    c.poly([(26, 738), (998, 738), (946, 676), (78, 676)], (247, 232, 201))
    c.poly([(78, 676), (946, 676), (938, 688), (86, 688)], (255, 248, 228))
    c.ellipse(512, 716, 330, 26, (120, 80, 40), 46)    # soft shadow


def draw_till(c):
    # Monitor with a simple glowing total made of bars, no words needed.
    c.rrect(838, 596, 34, 58, 8, TEAL_DEEP)
    outlined_rrect(c, 776, 424, 178, 180, 18, TEAL_DEEP, INK, 7)
    c.rrect(794, 442, 142, 144, 12, MINT)
    c.ellipse(894, 492, 30, 30, YELLOW)
    c.ellipse(894, 492, 21, 21, (240, 176, 64))
    c.ellipse(894, 492, 10, 10, YELLOW)
    for i, w in enumerate((104, 78, 92)):
        c.rrect(812, 544 + i * 17, w, 9, 4, TEAL_DARK)
    # Barcode stripes the scanner just read, beside the coin total.
    for i, bw in enumerate((5, 3, 7, 3, 5, 3)):
        c.rect(806 + i * 9, 462, bw, 56, TEAL_DEEP)
    c.ellipse(928, 456, 8, 8, RED)
    # Keypad base and cash drawer.
    outlined_rrect(c, 762, 636, 206, 96, 16, (52, 72, 84), INK, 7)
    for row in range(3):
        for col in range(5):
            colr = CREAM if (row + col) % 3 else TEAL
            c.rrect(782 + col * 36, 652 + row * 24, 28, 17, 5, colr)
    c.rect(762, 716, 206, 8, INK)
    # The receipt that will not stop: one long curling strip down the front.
    strip = [(772, 640), (742, 700), (766, 770), (736, 846), (762, 922), (742, 986)]
    c.chain(strip, 44, GREY)
    c.chain(strip, 36, PAPER)
    for i in range(9):
        y = 676 + i * 36
        x = 752 + (14 if i % 2 else -10)
        c.capsule(x - 11, y, x + 11, y + 4, 6, GREY)


def draw_counter_items(c):
    # Coffee, because it is 3 a.m. and the shift is long.
    c.arc(292, 676, 26, 13, -70, 80, RED)
    outlined_rrect(c, 206, 632, 84, 84, 14, RED, INK, 6)
    c.ellipse(248, 636, 40, 13, (96, 58, 36))
    c.ellipse(248, 634, 30, 9, (128, 82, 50))
    c.ellipse(248, 678, 20, 20, PAPER)
    c.ellipse(248, 678, 12, 12, YELLOW)
    for x in (238, 258):
        c.chain([(x, 610), (x - 6, 594), (x + 4, 580)], 6, (255, 255, 255), 95)
    # Scanner glass glowing red under a tin of tuna.
    outlined_rrect(c, 606, 700, 158, 34, 12, (44, 54, 66), INK, 6)
    c.rrect(622, 708, 126, 18, 8, (120, 30, 40))
    c.rrect(622, 714, 126, 7, 3, RED)
    for x in (640, 685, 730):
        c.capsule(x, 706, x - 8, 664, 6, RED, 150)
    c.rrect(632, 624, 104, 86, 10, (84, 150, 230))
    c.rect(632, 654, 104, 34, PAPER)
    c.ellipse(684, 626, 52, 15, (196, 206, 214))
    c.ellipse(684, 626, 39, 10, GREY)
    # Little fish on the label says what the tin is.
    c.ellipse(676, 671, 23, 13, (84, 150, 230))
    c.poly([(695, 671), (718, 657), (718, 685)], (84, 150, 230))
    c.ellipse(664, 667, 4, 4, PAPER)


def draw_paws(c):
    # Left paw resting by the coffee; right paw pressing the tin to scan it.
    c.capsule(398, 600, 322, 688, 66, FUR_LINE)
    c.capsule(398, 600, 322, 688, 54, ORANGE)
    outlined_ellipse(c, 314, 696, 46, 30, ORANGE, FUR_LINE, 6)
    for dx in (-22, 0, 22):
        c.capsule(314 + dx, 682, 314 + dx, 700, 6, FUR_LINE)
    c.capsule(622, 596, 656, 630, 62, FUR_LINE)
    c.capsule(622, 596, 656, 630, 50, ORANGE)
    # Paw draped over the near rim of the tin, label still on show.
    outlined_ellipse(c, 660, 622, 42, 26, ORANGE, FUR_LINE, 6)
    for dx in (-22, 0, 22):
        c.capsule(660 + dx, 610, 660 + dx, 630, 6, FUR_LINE)


def render():
    c = Canvas()
    draw_background(c)
    draw_fridge(c)
    draw_shelves(c)
    draw_cat_body(c)
    draw_cat_head(c)
    draw_counter(c)
    draw_till(c)
    draw_counter_items(c)
    draw_paws(c)
    return c.buf


def downsample(buf):
    out = bytearray(SIZE * SIZE * 3)
    for y in range(SIZE):
        for x in range(SIZE):
            dst = (y * SIZE + x) * 3
            for ch in range(3):
                total = 0
                for dy in range(SS):
                    row = ((y * SS + dy) * W + x * SS) * 3 + ch
                    for dx in range(SS):
                        total += buf[row + dx * 3]
                out[dst + ch] = total // (SS * SS)
    return bytes(out)


def write_png(path, pixels):
    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(
            ">I", zlib.crc32(body) & 0xFFFFFFFF)

    raw = bytearray()
    stride = SIZE * 3
    for y in range(SIZE):
        raw.append(0)
        raw.extend(pixels[y * stride:(y + 1) * stride])
    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    write_png(os.path.join(out_dir, "entry.png"), downsample(render()))


if __name__ == "__main__":
    main()
