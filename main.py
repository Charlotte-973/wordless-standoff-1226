#!/usr/bin/env python3
"""Wordless Standoff: robot vacuum vs. one stubborn sock.

Pure-stdlib flat-cartoon renderer. Draws at 2x and box-downsamples for
anti-aliased edges, then writes a PNG with a hand-rolled encoder.
No text anywhere in the picture: the joke is all staging.
"""
import math
import os
import struct
import zlib

W = H = 1024
SS = 2                      # supersample factor
RW, RH = W * SS, H * SS
buf = bytearray(RW * RH * 3)


# ---------------------------------------------------------------- primitives
def _blend(x, y, r, g, b, a):
    if a >= 255:
        i = (y * RW + x) * 3
        buf[i], buf[i + 1], buf[i + 2] = r, g, b
    elif a > 0:
        i = (y * RW + x) * 3
        ia = 255 - a
        buf[i] = (r * a + buf[i] * ia) // 255
        buf[i + 1] = (g * a + buf[i + 1] * ia) // 255
        buf[i + 2] = (b * a + buf[i + 2] * ia) // 255


def span(y, x0, x1, col):
    """Fill a horizontal run (render pixels). col = (r,g,b) or (r,g,b,a)."""
    if y < 0 or y >= RH:
        return
    x0 = max(0, x0); x1 = min(RW - 1, x1)
    if x1 < x0:
        return
    r, g, b = col[0], col[1], col[2]
    a = col[3] if len(col) > 3 else 255
    if a >= 255:
        i = (y * RW + x0) * 3
        n = x1 - x0 + 1
        buf[i:i + n * 3] = bytes((r, g, b)) * n
    elif a > 0:
        ia = 255 - a
        i = (y * RW + x0) * 3
        for _ in range(x0, x1 + 1):
            buf[i] = (r * a + buf[i] * ia) // 255
            buf[i + 1] = (g * a + buf[i + 1] * ia) // 255
            buf[i + 2] = (b * a + buf[i + 2] * ia) // 255
            i += 3


def rect(x, y, w, h, col):
    x0, y0 = int(x * SS), int(y * SS)
    x1, y1 = int((x + w) * SS) - 1, int((y + h) * SS) - 1
    for yy in range(y0, y1 + 1):
        span(yy, x0, x1, col)


def ellipse(cx, cy, rx, ry, col):
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    y0, y1 = int(cy - ry), int(cy + ry)
    for yy in range(y0, y1 + 1):
        t = (yy - cy) / ry
        if abs(t) > 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        span(yy, int(cx - dx), int(cx + dx), col)


def circle(cx, cy, r, col):
    ellipse(cx, cy, r, r, col)


def poly(points, col):
    """Scanline polygon fill, points in logical coords."""
    pts = [(x * SS, y * SS) for x, y in points]
    ys = [p[1] for p in pts]
    y0, y1 = max(0, int(min(ys))), min(RH - 1, int(max(ys)))
    n = len(pts)
    for yy in range(y0, y1 + 1):
        yc = yy + 0.5
        xs = []
        for i in range(n):
            x1, y1p = pts[i]
            x2, y2p = pts[(i + 1) % n]
            if (y1p <= yc < y2p) or (y2p <= yc < y1p):
                xs.append(x1 + (yc - y1p) / (y2p - y1p) * (x2 - x1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            span(yy, int(xs[i]), int(xs[i + 1]), col)


def thick_line(points, width, col, closed=False):
    """Polyline with round joints/caps, drawn as quads + joint discs."""
    pts = list(points) + ([points[0]] if closed else [])
    hw = width / 2.0
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        dx, dy = x2 - x1, y2 - y1
        ln = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / ln * hw, dx / ln * hw
        poly([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
              (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], col)
    for x, y in points:
        circle(x, y, hw, col)


def arc(cx, cy, rx, ry, a0, a1, width, col, steps=40):
    pts = [(cx + rx * math.cos(a0 + (a1 - a0) * i / steps),
            cy + ry * math.sin(a0 + (a1 - a0) * i / steps))
           for i in range(steps + 1)]
    thick_line(pts, width, col)


def rot_ellipse_pts(cx, cy, rx, ry, ang, steps=48):
    ca, sa = math.cos(ang), math.sin(ang)
    return [(cx + rx * math.cos(t) * ca - ry * math.sin(t) * sa,
             cy + rx * math.cos(t) * sa + ry * math.sin(t) * ca)
            for t in [2 * math.pi * i / steps for i in range(steps)]]


def star(cx, cy, r_out, r_in, col, rot=-math.pi / 2, points=5):
    pts = []
    for i in range(points * 2):
        r = r_out if i % 2 == 0 else r_in
        a = rot + i * math.pi / points
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    poly(pts, col)


# ------------------------------------------------------------------- palette
INK      = (43, 32, 38)
WALL     = (244, 205, 160)
WALL_LO  = (232, 183, 133)
FLOOR    = (168, 108, 66)
FLOOR_D  = (146, 90, 52)
SOFA     = (94, 128, 124)
SOFA_D   = (74, 104, 100)
RUG      = (172, 52, 48)
RUG_D    = (138, 38, 40)
RUG_IN   = (196, 84, 62)
CREAM    = (250, 238, 205)
GOLD     = (240, 178, 74)
TEAL     = (52, 140, 150)
VAC      = (226, 232, 236)
VAC_D    = (120, 138, 150)
VAC_DD   = (70, 86, 100)
HAT      = (146, 92, 48)
HAT_D    = (112, 66, 34)
SOCK     = (250, 244, 226)
SOCK_SH  = (226, 210, 182)
RED      = (205, 52, 52)
DUST     = (216, 196, 168)
SHADOW   = (60, 30, 30, 90)
BEAM     = (255, 226, 140, 70)


# --------------------------------------------------------------------- scene
def background():
    rect(0, 0, W, 470, WALL)
    rect(0, 430, W, 44, WALL_LO)                       # skirting band
    rect(0, 470, W, H - 470, FLOOR)
    for i in range(9):                                  # floor planks
        y = 500 + i * 62
        thick_line([(0, y), (W, y - 26)], 4, FLOOR_D)
    for x in range(-200, 1300, 190):                    # plank seams
        thick_line([(x, 470), (x - 130, H)], 3, FLOOR_D)
    # window, high noon sun dead centre
    rect(402, 52, 220, 252, (120, 78, 48))
    rect(416, 66, 192, 224, (176, 222, 238))
    circle(512, 150, 52, (255, 214, 84))
    circle(512, 150, 40, (255, 232, 140))
    for a in range(0, 360, 30):                         # sun rays
        t = math.radians(a)
        thick_line([(512 + 60 * math.cos(t), 150 + 60 * math.sin(t)),
                    (512 + 78 * math.cos(t), 150 + 78 * math.sin(t))],
                   7, (255, 196, 64))
    thick_line([(512, 66), (512, 290)], 10, (120, 78, 48))
    thick_line([(416, 178), (608, 178)], 10, (120, 78, 48))
    poly([(402, 52), (352, 40), (366, 320), (402, 304)], (178, 62, 58))   # curtains
    poly([(622, 52), (672, 40), (658, 320), (622, 304)], (178, 62, 58))
    # sunbeam raking down onto the rug arena
    poly([(424, 300), (606, 300), (800, 950), (252, 950)], (255, 226, 140, 96))
    # crooked picture: a lone cactus (no words, just mood)
    poly([(96, 96), (252, 78), (264, 238), (108, 254)], (120, 78, 48))
    poly([(112, 112), (238, 96), (248, 222), (122, 236)], (250, 230, 190))
    ellipse(180, 200, 52, 20, (232, 183, 133))
    thick_line([(180, 214), (180, 140)], 20, (70, 140, 84))
    thick_line([(180, 168), (146, 168), (146, 138)], 15, (70, 140, 84))
    thick_line([(180, 156), (214, 156), (214, 124)], 15, (70, 140, 84))
    # wall clock, both hands straight up: noon
    circle(856, 158, 62, (120, 78, 48))
    circle(856, 158, 52, CREAM)
    for a in range(0, 360, 90):
        t = math.radians(a)
        circle(856 + 40 * math.cos(t), 158 + 40 * math.sin(t), 5, INK)
    thick_line([(856, 158), (856, 118)], 8, INK)
    thick_line([(856, 158), (856, 128)], 11, INK)
    circle(856, 158, 7, RED)
    # sofa behind the arena: low back, seat cushions, throw pillows
    rect(150, 424, 724, 128, SOFA)
    rect(150, 424, 724, 24, SOFA_D)
    for x in (392, 632):
        thick_line([(x, 432), (x, 548)], 6, SOFA_D)
    for x in (268, 512, 756):                           # seat cushions
        ellipse(x, 556, 118, 30, (110, 146, 140))
        arc(x, 556, 118, 30, 0, math.pi, 5, SOFA_D)
    rect(112, 462, 64, 128, SOFA_D)                     # arms
    rect(848, 462, 64, 128, SOFA_D)
    ellipse(144, 462, 34, 18, SOFA)
    ellipse(880, 462, 34, 18, SOFA)
    poly([(196, 470), (258, 458), (268, 524), (204, 534)], GOLD)   # pillows
    poly([(766, 458), (828, 470), (820, 534), (756, 524)], (196, 84, 62))
    # overturned plant pot, casualty of an earlier round
    poly([(64, 600), (150, 588), (138, 648), (78, 656)], (190, 96, 58))
    ellipse(104, 592, 44, 13, (120, 66, 40))
    for dx, dy in ((-38, -34), (-8, -52), (26, -40), (48, -18)):
        thick_line([(104, 590), (104 + dx, 590 + dy)], 9, (70, 140, 84))
        circle(104 + dx, 590 + dy, 11, (86, 162, 98))
    ellipse(196, 650, 52, 14, (96, 66, 44, 160))        # spilled soil


def rug():
    poly([(150, 612), (874, 612), (986, 962), (38, 962)], RUG_D)
    poly([(168, 628), (856, 628), (962, 944), (62, 944)], RUG)
    poly([(216, 662), (808, 662), (892, 912), (132, 912)], RUG_IN)
    poly([(216, 662), (808, 662), (892, 912), (132, 912)], (0, 0, 0, 0))
    # border diamonds
    for i in range(11):
        x = 196 + i * 63
        poly([(x, 634), (x + 17, 648), (x, 662), (x - 17, 648)], GOLD)
        xb = 118 + i * 79
        poly([(xb, 916), (xb + 20, 932), (xb, 948), (xb - 20, 932)], GOLD)
    for i in range(4):
        y = 700 + i * 62
        xl, xr = 176 - i * 12, 848 + i * 12
        poly([(xl, y - 15), (xl + 15, y), (xl, y + 15), (xl - 15, y)], CREAM)
        poly([(xr, y - 15), (xr + 15, y), (xr, y + 15), (xr - 15, y)], CREAM)
    # inner medallion under the duel line
    ellipse(512, 812, 210, 62, (0, 0, 0, 0))
    arc(512, 812, 210, 62, 0, 2 * math.pi, 6, GOLD)
    arc(512, 812, 168, 46, 0, 2 * math.pi, 4, CREAM)
    # fringe
    for x in range(60, 980, 26):
        thick_line([(x, 962), (x - 4, 992)], 5, CREAM)
    # scuffed "bullet holes": crumb craters from previous draws
    for x, y, r in ((452, 758, 9), (576, 872, 11), (512, 700, 7),
                    (398, 878, 8), (636, 742, 8)):
        ellipse(x, y, r + 7, (r + 7) * 0.45, (90, 30, 30, 120))
        circle(x, y, r * 0.55, (70, 24, 24, 160))


def dust_puff(cx, cy, s, alpha=170):
    col = DUST + (alpha,)
    for dx, dy, r in ((0, 0, 30), (-30, 8, 22), (30, 10, 24),
                      (-14, -16, 20), (16, -14, 18)):
        circle(cx + dx * s, cy + dy * s, r * s, col)


def vacuum():
    cx, cy = 262, 716
    # long noon shadow stretching right, toward the sock
    poly([(110, 830), (430, 830), (620, 928), (270, 940)], (60, 30, 30, 130))
    dust_puff(104, 800, 1.2)
    dust_puff(150, 852, 0.9, 150)
    # body: tall side wall then top deck, dark outline so it pops off the rug
    ellipse(cx, cy + 96, 184, 78, VAC_DD)
    rect(cx - 184, cy, 368, 96, VAC_DD)
    ellipse(cx, cy + 88, 184, 74, VAC_D)
    rect(cx - 184, cy - 4, 368, 92, VAC_D)
    ellipse(cx, cy, 184, 86, VAC)
    ellipse(cx, cy - 8, 156, 68, (240, 245, 248))
    arc(cx, cy, 184, 86, 0.1, math.pi - 0.1, 7, INK)    # deck rim outline
    arc(cx, cy + 88, 184, 74, 0.1, math.pi - 0.1, 7, INK)   # base outline
    thick_line([(cx - 184, cy + 6), (cx - 184, cy + 88)], 7, INK)
    arc(cx, cy - 6, 156, 68, 0.15, math.pi - 0.15, 5, VAC_D)   # deck seam
    # lidar turret peeking out from under the hat brim
    ellipse(cx + 30, cy - 52, 42, 18, VAC_DD)
    rect(cx - 12, cy - 84, 84, 34, VAC_D)
    ellipse(cx + 30, cy - 84, 42, 17, VAC)
    circle(cx + 30, cy - 88, 12, RED)                   # sensor eye on turret
    circle(cx + 34, cy - 92, 4, (255, 255, 255))
    # control buttons + sheriff star badge on the deck
    circle(cx + 104, cy - 34, 15, TEAL)
    arc(cx + 104, cy - 34, 15, 15, 0, 2 * math.pi, 4, VAC_DD)
    circle(cx + 140, cy - 8, 10, GOLD)
    star(cx - 96, cy - 22, 27, 12, GOLD)
    # vents on the flank
    for i in range(4):
        thick_line([(cx - 158 + i * 6, cy + 40 + i * 14),
                    (cx - 88 + i * 6, cy + 36 + i * 14)], 7, VAC_DD)
    # bumper band low on the front (right) face
    arc(cx, cy + 62, 180, 72, -0.35, 0.75, 20, VAC_DD)
    # ONE big angry sensor eye glaring right, under a slanted brow plate
    ellipse(cx + 122, cy + 34, 40, 33, (255, 255, 255))
    arc(cx + 122, cy + 34, 40, 33, 0, 2 * math.pi, 6, INK)
    circle(cx + 140, cy + 36, 15, INK)
    circle(cx + 145, cy + 30, 5, (255, 255, 255))
    thick_line([(cx + 78, cy - 4), (cx + 164, cy + 14)], 15, INK)
    # gritted grille "teeth" below the eye: white vent slats in a dark slot
    poly([(cx + 82, cy + 92), (cx + 158, cy + 92), (cx + 150, cy + 122),
          (cx + 90, cy + 122)], INK)
    for i in range(4):
        x = cx + 98 + i * 16
        thick_line([(x, cy + 97), (x - 2, cy + 117)], 7, (255, 255, 255))
    # cowboy hat sitting ON the deck, tilted low
    hx, hy = cx - 52, cy - 74
    poly(rot_ellipse_pts(hx, hy, 118, 30, -0.16), HAT_D)
    poly(rot_ellipse_pts(hx, hy - 7, 118, 30, -0.16), HAT)
    poly([(hx - 58, hy - 12), (hx - 44, hy - 74), (hx - 12, hy - 58),
          (hx + 22, hy - 76), (hx + 52, hy - 66), (hx + 58, hy - 8)], HAT)
    poly([(hx - 56, hy - 26), (hx + 56, hy - 20), (hx + 58, hy - 6),
          (hx - 58, hy - 12)], RED)                     # hat band
    # side brush: the gunslinger hand, hovering by its "holster"
    bx, by = cx + 206, cy + 116
    poly([(bx - 16, by - 66), (bx + 34, by - 58), (bx + 28, by + 6),
          (bx - 8, by + 2)], HAT_D)                     # holster pouch
    thick_line([(bx - 40, by - 58), (bx + 30, by - 48)], 10, HAT_D)  # belt
    for a in (-2.6, -2.0, -1.4, -0.8, -0.2, 0.4):       # bristle fingers
        thick_line([(bx, by), (bx + 74 * math.cos(a), by + 74 * math.sin(a))],
                   9, GOLD)
        circle(bx + 74 * math.cos(a), by + 74 * math.sin(a), 7, GOLD)
    circle(bx, by, 19, VAC_DD)
    circle(bx, by, 9, INK)
    # revving tremble arcs behind the body
    for r in (216, 240):
        arc(cx, cy + 20, r, r * 0.52, math.pi * 0.72, math.pi * 1.18, 6,
            (90, 60, 50, 150))
    dust_puff(cx + 236, cy + 128, 0.7, 130)


def sock():
    # long shadow reaching left, toward the vacuum
    poly([(660, 838), (856, 838), (540, 932), (420, 918)], (60, 30, 30, 130))
    outline = [(742, 398), (848, 388), (858, 520), (862, 656), (852, 758),
               (826, 806), (700, 812), (652, 800), (632, 762), (646, 724),
               (700, 706), (738, 696), (734, 540), (736, 452)]
    poly(outline, SOCK)
    # lumpy shading down the back of the leg
    poly([(806, 396), (848, 388), (858, 520), (862, 656), (852, 758),
          (826, 806), (782, 810), (800, 640), (798, 500)], SOCK_SH)
    # stripes: leg bands
    for y, col in ((470, RED), (512, TEAL), (640, RED), (676, TEAL)):
        poly([(737, y), (856, y - 4), (858, y + 26), (736, y + 30)], col)
    # stripes: foot bands + toe cap
    poly([(700, 706), (736, 700), (736, 810), (700, 812)], TEAL)
    poly([(632, 762), (646, 724), (676, 714), (676, 808), (652, 800)], RED)
    ellipse(812, 736, 26, 36, SOCK_SH)                  # heel lump
    # cuff with ribbing
    poly([(736, 452), (734, 398), (848, 388), (854, 446)], RED)
    for x in range(752, 848, 16):
        thick_line([(x, 398), (x + 2, 446)], 5, (168, 38, 38))
    # bandana knot at the side of the cuff
    circle(862, 430, 15, TEAL)
    poly([(862, 430), (902, 462), (884, 496), (856, 452)], TEAL)
    poly([(862, 430), (838, 478), (866, 492), (870, 448)], (40, 112, 122))
    # arms akimbo: elbows out, fists on hips, utterly unbothered (lying)
    thick_line([(742, 566), (668, 632), (744, 672)], 17, SOCK_SH)
    thick_line([(742, 566), (668, 632), (744, 672)], 17, (0, 0, 0, 0))
    thick_line([(854, 560), (934, 624), (848, 668)], 17, SOCK_SH)
    circle(744, 672, 17, SOCK)                          # fists
    circle(848, 668, 17, SOCK)
    arc(744, 672, 17, 17, 0, 2 * math.pi, 4, INK)
    arc(848, 668, 17, 17, 0, 2 * math.pi, 4, INK)
    # outline last so stripes stay inside the silhouette
    thick_line(outline, 7, INK, closed=True)
    # face: narrowed eyes staring left, gritted mouth
    ellipse(776, 548, 17, 12, (255, 255, 255))
    ellipse(820, 546, 17, 12, (255, 255, 255))
    circle(766, 550, 7, INK)
    circle(810, 548, 7, INK)
    thick_line([(756, 526), (794, 540)], 9, INK)        # brows, angled down-in
    thick_line([(840, 524), (804, 538)], 9, INK)
    rect(772, 586, 54, 17, (255, 255, 255))             # gritted teeth
    arc(799, 594, 30, 13, 0, 2 * math.pi, 5, INK)
    for x in (786, 799, 812):
        thick_line([(x, 587), (x, 602)], 4, INK)
    thick_line([(772, 594), (826, 594)], 4, INK)
    circle(752, 578, 11, (244, 160, 140, 150))          # flushed cheeks
    circle(846, 574, 11, (244, 160, 140, 150))
    # one brave sweat drop + tremble lines betraying the nerves
    poly([(908, 336), (928, 382), (888, 382)], (110, 190, 235))
    circle(908, 386, 21, (110, 190, 235))
    circle(900, 378, 6, (255, 255, 255))
    for r in (30, 52):
        arc(800, 600, 108 + r, 196 + r, -0.5, 0.45, 6, (90, 60, 50, 140))
    dust_puff(884, 820, 0.75, 130)


def tumbleweed():
    """A dust bunny rolling through the duel line, classic western beat."""
    cx, cy = 566, 872
    ellipse(cx, cy + 40, 66, 16, SHADOW)
    for i in range(26):
        a = i * 2.39996                                  # golden-angle spray
        r1 = 18 + (i % 5) * 7
        r2 = 46 + (i % 4) * 9
        thick_line([(cx + r1 * math.cos(a), cy + r1 * math.sin(a) * 0.82),
                     (cx + r2 * math.cos(a + 0.5),
                      cy + r2 * math.sin(a + 0.5) * 0.82)], 6, DUST)
    circle(cx, cy, 30, (198, 174, 142))
    circle(cx - 12, cy - 8, 18, (214, 192, 160))
    # motion arcs + trailing dust
    for r in (74, 98):
        arc(cx, cy, r, r * 0.8, math.pi * 0.85, math.pi * 1.45, 6,
            (90, 60, 50, 130))
    dust_puff(cx - 96, cy + 26, 0.55, 110)
    dust_puff(cx + 104, cy + 30, 0.45, 90)


def foreground():
    # scattered crumbs: the stakes of the duel
    for x, y, r in ((470, 902, 8), (548, 916, 6), (606, 896, 7),
                    (430, 928, 5), (512, 936, 6), (664, 922, 5)):
        circle(x, y, r, (222, 178, 110))
        circle(x - r // 3, y - r // 3, max(2, r // 3), (240, 206, 150))
    # warm vignette
    for i in range(46):
        a = int(120 * (1 - i / 46) ** 2)
        rect(0, i * 2, W, 2, (70, 36, 26, a // 2))
        rect(0, H - i * 2 - 2, W, 2, (70, 36, 26, a))
        rect(i * 2, 0, 2, H, (70, 36, 26, a // 2))
        rect(W - i * 2 - 2, 0, 2, H, (70, 36, 26, a // 2))


def render():
    background()
    rug()
    vacuum()
    sock()
    tumbleweed()
    foreground()


# ------------------------------------------------------------------ PNG out
def downsample():
    out = bytearray(W * H * 3)
    for y in range(H):
        r0 = (2 * y) * RW * 3
        r1 = (2 * y + 1) * RW * 3
        o = y * W * 3
        for x in range(W):
            i0 = r0 + x * 6
            i1 = r1 + x * 6
            out[o] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3]) >> 2
            out[o + 1] = (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1] + buf[i1 + 4]) >> 2
            out[o + 2] = (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2] + buf[i1 + 5]) >> 2
            o += 3
    return out


def write_png(path, pixels):
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


def main():
    render()
    pixels = downsample()
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    try:
        os.makedirs(out_dir, exist_ok=True)
        write_png(os.path.join(out_dir, "entry.png"), pixels)
    except OSError:
        os.makedirs("output", exist_ok=True)
        write_png(os.path.join("output", "entry.png"), pixels)


if __name__ == "__main__":
    main()
