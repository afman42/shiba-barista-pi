#!/usr/bin/env python3
"""Original wordless Shiba cafe illustration. Python standard library only."""
import math
import os
from pathlib import Path
import struct
import zlib

SIZE = 1024
SCALE = 2
INK = '#50352f'
FUR = '#dc8d45'
CREAM = '#fff1d4'
TEAL = '#286e69'


def color(value):
    if isinstance(value, str):
        return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5))
    return value


class Canvas:
    """RGB bytearray, pixel-center scanlines, source-over alpha, 2x AA."""
    def __init__(self):
        self.w = self.h = SIZE * SCALE
        self.pixels = bytearray(self.w * self.h * 3)
        self.tables = {}

    def span(self, y, left, right, fill, alpha=255):
        if not 0 <= y < self.h:
            return
        left, right = max(0, left), min(self.w, right)
        if left >= right:
            return
        start = (y * self.w + left) * 3
        end = (y * self.w + right) * 3
        rgb = color(fill)
        if alpha == 255:
            self.pixels[start:end] = bytes(rgb) * (right - left)
        elif alpha:
            key = rgb, alpha
            if key not in self.tables:
                self.tables[key] = tuple(bytes((v * alpha + p * (255 - alpha) + 127) // 255
                                              for p in range(256)) for v in rgb)
            for c, table in enumerate(self.tables[key]):
                self.pixels[start + c:end:3] = self.pixels[start + c:end:3].translate(table)

    def polygon(self, points, fill, alpha=255):
        pts = [(x * SCALE, y * SCALE) for x, y in points]
        edges = list(zip(pts, pts[1:] + pts[:1]))
        lo = max(0, math.ceil(min(y for x, y in pts) - .5))
        hi = min(self.h, math.ceil(max(y for x, y in pts) - .5))
        for y in range(lo, hi):
            scan = y + .5
            xs = sorted(x1 + (scan - y1) * (x2 - x1) / (y2 - y1)
                        for (x1, y1), (x2, y2) in edges
                        if min(y1, y2) <= scan < max(y1, y2))
            for i in range(0, len(xs) - 1, 2):
                self.span(y, math.ceil(xs[i] - .5), math.ceil(xs[i + 1] - .5), fill, alpha)

    def ellipse(self, cx, cy, rx, ry, fill, alpha=255):
        cx, cy, rx, ry = cx * SCALE, cy * SCALE, rx * SCALE, ry * SCALE
        for y in range(max(0, math.ceil(cy - ry - .5)),
                       min(self.h, math.ceil(cy + ry - .5))):
            t = (y + .5 - cy) / ry
            dx = rx * math.sqrt(max(0, 1 - t * t))
            self.span(y, math.ceil(cx - dx - .5), math.ceil(cx + dx - .5), fill, alpha)

    def stroke(self, points, fill=INK, width=8, closed=False):
        """Union of segment rectangles and disks: round joins and end caps."""
        pts = list(points)
        pairs = list(zip(pts, pts[1:]))
        if closed:
            pairs.append((pts[-1], pts[0]))
        r = width / 2
        for (ax, ay), (bx, by) in pairs:
            length = math.hypot(bx - ax, by - ay)
            if length:
                nx, ny = -(by - ay) * r / length, (bx - ax) * r / length
                self.polygon([(ax + nx, ay + ny), (bx + nx, by + ny),
                              (bx - nx, by - ny), (ax - nx, ay - ny)], fill)
        for x, y in pts:
            self.ellipse(x, y, r, r, fill)

    def shape(self, points, fill, outline=INK, width=8):
        self.polygon(points, fill)
        if outline:
            self.stroke(points, outline, width, closed=True)

    def oval(self, cx, cy, rx, ry, fill, outline=INK, width=8):
        if outline:
            self.ellipse(cx, cy, rx + width / 2, ry + width / 2, outline)
        self.ellipse(cx, cy, rx, ry, fill)

    def png(self):
        """Exact 2x2 box average, RGB8 PNG, filter zero, verified CRC chunks."""
        rows = bytearray((SIZE * 3 + 1) * SIZE)
        stride = self.w * 3
        for y in range(SIZE):
            a, b = y * 2 * stride, (y * 2 + 1) * stride
            for c in range(3):
                avg = bytes((v1 + v2 + v3 + v4 + 2) // 4 for v1, v2, v3, v4 in zip(
                    self.pixels[a + c:a + stride:6], self.pixels[a + c + 3:a + stride:6],
                    self.pixels[b + c:b + stride:6], self.pixels[b + c + 3:b + stride:6]))
                offset = y * (SIZE * 3 + 1) + 1 + c
                rows[offset:offset + SIZE * 3:3] = avg
        def chunk(kind, data):
            return (struct.pack('>I', len(data)) + kind + data +
                    struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff))
        return (b'\x89PNG\r\n\x1a\n' +
                chunk(b'IHDR', struct.pack('>IIBBBBB', SIZE, SIZE, 8, 2, 0, 0, 0)) +
                chunk(b'IDAT', zlib.compress(rows, 9)) + chunk(b'IEND', b''))


def path(start, *segments):
    """Flatten L endpoints, Q control/end, C control/control/end in final pixels."""
    pts = [start]
    for seg in segments:
        p = pts[-1]
        if len(seg) == 2:
            pts.append(seg)
            continue
        length = sum(math.hypot(seg[i] - (p[0] if i == 0 else seg[i - 2]),
                                seg[i + 1] - (p[1] if i == 0 else seg[i - 1]))
                     for i in range(0, len(seg), 2))
        steps = max(8, math.ceil(length / 5))
        for i in range(1, steps + 1):
            t, u = i / steps, 1 - i / steps
            if len(seg) == 4:
                x = u * u * p[0] + 2 * u * t * seg[0] + t * t * seg[2]
                y = u * u * p[1] + 2 * u * t * seg[1] + t * t * seg[3]
            else:
                x = u**3 * p[0] + 3 * u * u * t * seg[0] + 3 * u * t * t * seg[2] + t**3 * seg[4]
                y = u**3 * p[1] + 3 * u * u * t * seg[1] + 3 * u * t * t * seg[3] + t**3 * seg[5]
            pts.append((x, y))
    return pts


def heart(cx, cy, sx, sy, angle=0):
    pts = []
    co, si = math.cos(angle), math.sin(angle)
    for i in range(97):
        t = 2 * math.pi * i / 96
        x = math.sin(t)**3 * sx
        y = -(13 * math.cos(t) - 5 * math.cos(2*t) - 2 * math.cos(3*t) - math.cos(4*t)) / 17 * sy
        pts.append((cx + x * co - y * si, cy + x * si + y * co))
    return pts


def background(c):
    for y in range(c.h):
        t = y / c.h
        c.span(y, 0, c.w, (int(253 - 9*t), int(243 - 22*t), int(223 - 29*t)))
    # Offset window shadow and soft blue/peach arched opening.
    arch = path((382, 762), (382, 382), (382, 89, 842, 89, 842, 382), (842, 762))
    c.polygon([(x + 13, y + 13) for x, y in arch], '#a66c4f', 28)
    c.shape(arch, '#d6e4df', '#d4a57e', 16)
    c.ellipse(729, 286, 65, 65, '#f6cd88')
    c.ellipse(714, 275, 51, 51, '#ffe2a6')
    c.shape(path((391, 599), (512, 534, 583, 632, 660, 584),
                 (734, 541, 789, 581, 832, 549), (832, 755), (391, 755)), '#b8cec4', None)
    c.stroke([(610, 185), (610, 730)], '#e9c8a3', 9)
    c.stroke([(392, 439), (831, 439)], '#e9c8a3', 9)
    # Warm pools of lamp light; flat silhouettes, no lettering.
    for x, y in ((104, 124), (884, 146)):
        for r, a in ((82, 8), (62, 12), (43, 18)):
            c.ellipse(x, y + 29, r, r * .80, '#ffcf75', a)
        c.stroke([(x, 0), (x, y - 47)], '#967d68', 4)
        c.oval(x, y + 7, 43, 12, '#ffdd92', '#876e57', 4)
        c.shape(path((x - 46, y + 4), (x - 33, y - 35), (x - 19, y - 48, x + 19, y - 48, x + 33, y - 35),
                     (x + 46, y + 4), (x + 12, y + 13, x - 17, y + 13, x - 46, y + 4)), '#43847a', '#6e6750', 5)
        c.stroke([(x - 23, y - 29), (x - 31, y - 6)], '#78a798', 4)
    # Three blank cups on wooden shelf.
    c.shape([(46, 280), (265, 280), (265, 296), (46, 296)], '#bd8658', '#967452', 4)
    c.stroke([(69, 298), (69, 319), (95, 298)], '#ac805c', 5)
    for x, fill, ht in ((89, '#f9e8c9', 48), (156, '#a4bdb0', 56), (220, '#e2b17f', 43)):
        c.oval(x + 18, 252, 15, 17, fill, '#9f8064', 4)
        c.ellipse(x + 18, 252, 8, 10, '#f9edda')
        c.shape(path((x - 22, 279 - ht), (x + 22, 279 - ht), (x + 20, 268, x + 13, 278, x, 278),
                     (x - 15, 278, x - 21, 268, x - 22, 279 - ht)), fill, '#9f8064', 4)
        c.oval(x, 279 - ht, 22, 6, '#8c725b', '#9f8064', 3)
    # Small plant, kept high and far from milk stream.
    c.shape([(886, 346), (951, 346), (939, 398), (898, 398)], '#ca8a66', '#a47756', 5)
    c.stroke([(892, 354), (946, 354)], '#ecb28c', 5)
    for tip, ctrl in (((881, 282), (900, 299)), ((958, 276), (938, 300)),
                      ((923, 245), (920, 287)), ((973, 320), (946, 314)), ((869, 318), (898, 321))):
        c.stroke(path((919, 346), (*ctrl, *tip)), '#69896b', 4)
        tx, ty = tip
        c.shape(path((tx, ty), (tx - 20, ty + 1, tx - 14, ty + 24, tx + 1, ty + 29),
                     (tx + 14, ty + 15, tx + 11, ty + 3, tx, ty)), '#72967a', None)


def counter(c):
    c.shape([(0, 787), (1024, 787), (1024, 868), (0, 868)], '#c99662', INK, 8)
    c.polygon([(0, 793), (1024, 793), (1024, 821), (0, 821)], '#e6b881')
    c.stroke([(0, 839), (1024, 839)], '#b78252', 3)
    for x in (164, 490, 963):
        c.stroke([(x, 794), (x + 36, 836)], '#b38156', 2.5)
    for pts in ([(24, 816), (115, 816)], [(339, 808), (399, 808)], [(859, 824), (990, 824)]):
        c.stroke(pts, '#f0c998', 3)
    c.shape([(0, 867), (1024, 867), (1024, 1024), (0, 1024)], '#245b59', INK, 8)
    c.polygon([(0, 873), (1024, 873), (1024, 895), (0, 895)], '#1c4d4c')
    for x in (34, 348, 662, 976):
        c.stroke([(x, 917), (x, 1024)], '#3b7068', 3)
    c.stroke([(34, 916), (976, 916)], '#3b7068', 3)


def shiba(c):
    # Curled tail: orange outer spiral, broad cream underside, dark curl.
    c.shape(path((283, 747), (184, 775, 109, 717, 126, 644),
                 (142, 570, 236, 560, 261, 615), (285, 672, 220, 716, 186, 675),
                 (178, 663, 181, 643, 196, 638), (209, 668, 244, 663, 252, 683),
                 (272, 699, 291, 719, 283, 747)), FUR, INK, 9)
    c.shape(path((270, 731), (183, 753, 139, 714, 142, 664),
                 (146, 624, 175, 605, 201, 611), (169, 625, 164, 659, 183, 684),
                 (202, 714, 242, 705, 259, 689)), CREAM, None)
    c.stroke(path((196, 638), (169, 647, 187, 688, 219, 683), (255, 680, 271, 642, 255, 615)), INK, 7)
    # Shirt silhouette and orange shoulder on right.
    c.shape(path((297, 527), (239, 565, 225, 674, 223, 797),
                 (562, 797), (578, 690, 574, 572, 510, 542)), '#f8f2dd', INK, 9)
    c.shape(path((505, 558), (542, 543, 568, 555, 588, 578),
                 (613, 556, 645, 514, 665, 481), (681, 457, 719, 456, 734, 481),
                 (745, 508, 699, 541, 675, 559), (641, 599, 612, 651, 565, 650),
                 (535, 645, 507, 618, 505, 558)), FUR, INK, 9)
    c.shape(path((567, 614), (609, 615, 636, 565, 667, 543),
                 (681, 531, 696, 528, 711, 516), (702, 541, 680, 555, 669, 570),
                 (636, 619, 613, 651, 579, 640)), '#c27637', None)
    c.shape(path((529, 554), (552, 554, 569, 564, 589, 581), (581, 614, 559, 629, 546, 628),
                 (519, 615, 511, 583, 529, 554)), '#fff7e6', INK, 7)
    c.stroke(path((548, 576), (554, 588, 571, 600)), '#d5d7c3', 5)
    # Apron straps meet broad front bib.
    c.shape([(289, 551), (319, 549), (352, 622), (322, 641)], TEAL, INK, 6)
    c.shape([(483, 552), (507, 558), (492, 638), (466, 627)], TEAL, INK, 6)
    c.shape(path((321, 616), (349, 640, 450, 653, 491, 622),
                 (523, 672, 538, 745, 542, 797), (261, 797), (268, 689, 289, 644, 321, 616)), TEAL, INK, 9)
    c.shape(path((289, 729), (289, 774), (520, 774), (530, 796), (263, 796), (273, 737)), '#245b58', None)
    c.stroke(path((303, 674), (286, 726, 287, 768)), '#548e7f', 5)
    # Raise pocket opening above crossed forearm; warm seam defines workwear.
    c.shape(path((355, 694), (461, 694), (458, 761, 447, 778, 409, 778),
                 (368, 778, 356, 758, 355, 694)), '#468e7e', '#173f3e', 6)
    c.stroke([(366, 706), (451, 706)], '#d9c99a', 4)
    for x, y in ((330, 637), (478, 642)):
        c.oval(x, y, 6, 6, '#dcb46d', '#244c46', 3)
    # Shirt collar and red neckerchief; no insignia.
    c.shape([(329, 530), (411, 565), (370, 609), (315, 562)], '#fff9e8', INK, 6)
    c.shape([(411, 565), (483, 540), (502, 579), (453, 609)], '#fff9e8', INK, 6)
    c.shape(path((401, 574), (377, 607), (395, 640), (416, 601), (448, 631), (454, 599), (424, 578)), '#bd5650', INK, 5)
    c.oval(412, 584, 17, 13, '#d96c57', INK, 5)
    # Upright ears, swept slightly backward with dark tips.
    c.shape(path((253, 348), (223, 260, 228, 202, 242, 183),
                 (257, 182, 314, 239, 337, 285), (312, 330)), FUR, INK, 9)
    c.shape(path((236, 220), (234, 198, 241, 186, 245, 191), (263, 208), (255, 238)), '#805035', None)
    c.shape(path((254, 304), (244, 256, 245, 227, 252, 222), (275, 241, 294, 271, 302, 302)), '#e6a193', INK, 5)
    c.shape(path((438, 288), (456, 225, 487, 191, 505, 195),
                 (527, 225, 550, 306, 534, 359)), FUR, INK, 9)
    c.shape([(484, 216), (505, 198), (522, 230), (515, 246)], '#805035', None)
    c.shape(path((472, 289), (481, 246, 491, 229, 501, 228), (515, 262, 519, 288, 512, 314)), '#e6a193', INK, 5)
    # Big asymmetrical head silhouette with cheek ruff, leaning into pour.
    head = path((259, 326), (289, 267, 408, 256, 469, 298),
                (513, 317, 547, 351, 552, 395), (574, 425), (559, 429),
                (579, 458), (560, 459), (567, 487), (551, 484),
                (546, 536, 482, 573, 417, 569),
                (353, 577, 282, 543, 259, 504), (236, 509), (244, 486),
                (221, 483), (236, 462), (217, 451), (235, 434),
                (217, 426), (242, 408), (226, 398), (245, 380),
                (243, 350, 250, 337, 259, 326))
    c.shape(head, FUR, INK, 10)
    # Golden forehead plane and cream cheek masks preserve breed silhouette.
    c.shape(path((269, 355), (295, 294, 391, 286, 448, 313),
                 (471, 324, 490, 340, 502, 355), (450, 336, 421, 350, 403, 384),
                 (356, 363, 314, 352, 269, 378)), '#eda85a', None)
    c.shape(path((246, 442), (270, 412, 303, 404, 330, 418),
                 (363, 435, 377, 473, 416, 473), (459, 445, 511, 447, 549, 477),
                 (546, 536, 482, 567, 417, 562), (352, 568, 280, 538, 262, 496),
                 (242, 499), (253, 481), (234, 478), (250, 463), (235, 451)), CREAM, None)
    c.shape(path((467, 377), (491, 362, 519, 386, 526, 414),
                 (514, 409, 503, 399, 488, 401)), '#ffedcb', None)
    # Three ruff tufts break flat cheek fill; warm shadow grounds tilted head.
    c.shape(path((268, 475), (286, 509, 338, 541, 389, 549),
                 (347, 545, 311, 529, 288, 510), (275, 506), (281, 497),
                 (266, 491), (276, 485)), '#e9c99a', None)
    c.stroke(path((283, 438), (299, 433, 309, 438)), '#fdf8e8', 5)
    c.ellipse(319, 451, 24, 12, '#e1a780', 105)
    c.ellipse(530, 454, 17, 10, '#e1a780', 90)
    # Narrowed eyes look down-right. Heavy upper lid, small cream lower glint.
    c.shape(path((324, 395), (345, 399, 365, 405, 389, 400),
                 (377, 424, 351, 429, 334, 416)), '#362e2b', None)
    c.stroke(path((323, 395), (354, 411, 389, 400)), INK, 8)
    c.ellipse(374, 411, 4, 4, '#fff3d4')
    c.shape(path((459, 411), (475, 416, 493, 423, 513, 418),
                 (504, 441, 480, 445, 465, 430)), '#362e2b', None)
    c.stroke(path((458, 410), (486, 429, 513, 418)), INK, 8)
    c.ellipse(501, 430, 3.5, 3.5, '#fff3d4')
    c.stroke(path((324, 366), (349, 367, 380, 384)), INK, 9)
    c.stroke(path((465, 385), (485, 384, 506, 397)), INK, 8)
    c.stroke(path((400, 382), (405, 389, 407, 397)), '#b97239', 4)
    # Muzzle projects toward cup; large dark triangle nose, tiny side tongue.
    c.shape(path((410, 458), (430, 437, 482, 438, 507, 459),
                 (533, 478, 533, 509, 506, 521), (478, 542, 430, 533, 412, 514),
                 (393, 497, 394, 475, 410, 458)), '#fff5dc', None)
    c.shape(path((458, 457), (471, 446, 493, 448, 507, 460),
                 (507, 475, 489, 487, 477, 483), (463, 479, 450, 465, 458, 457)), '#382e2a', INK, 5)
    c.ellipse(478, 458, 12, 4, '#887369')
    c.stroke(path((482, 482), (484, 495), (475, 505, 459, 501)), INK, 5)
    c.stroke(path((484, 495), (506, 512, 521, 493)), INK, 5)
    # Broader side tongue retains pink silhouette at thumbnail size.
    c.shape(path((512, 502), (535, 502, 552, 516, 541, 531),
                 (530, 547, 513, 528, 512, 502)), '#ed8c91', INK, 4)
    c.stroke(path((521, 510), (529, 517, 533, 529)), '#bb6069', 3)
    # One sweat bead, not a second eye.
    c.shape(path((286, 362), (275, 379, 271, 386, 279, 393),
                 (291, 401, 302, 388, 296, 378), (286, 362)), '#aad6cf', INK, 4)
    c.stroke([(286, 380), (284, 386)], '#f9fff0', 3)
    # Tiny tilted coffee cap between ears.
    c.shape(path((333, 285), (333, 256, 355, 238, 380, 245),
                 (413, 247, 440, 267, 441, 285), (380, 301)), TEAL, INK, 7)
    c.shape(path((324, 285), (366, 273, 423, 277, 452, 296),
                 (452, 307, 425, 313, 408, 308), (357, 297, 332, 302, 324, 285)), '#235b57', INK, 6)
    c.stroke(path((347, 266), (363, 253, 388, 259)), '#74a18d', 4)
    # Lower arm crosses apron and steadies saucer edge; paw drawn after cup.
    c.shape(path((266, 638), (246, 684, 275, 730, 318, 740),
                 (392, 758, 490, 759, 588, 759), (623, 756, 636, 777, 616, 797),
                 (551, 825, 405, 805, 322, 798), (247, 796, 210, 722, 227, 671)), FUR, INK, 9)
    c.shape(path((278, 741), (362, 776, 510, 771, 581, 777),
                 (594, 781, 610, 786, 613, 792), (529, 806, 392, 796, 324, 789),
                 (296, 781, 281, 763, 278, 741)), '#f5d5a3', None)
    c.shape(path((228, 657), (249, 635, 273, 637, 288, 659),
                 (294, 676, 282, 699, 265, 703), (246, 699, 231, 680, 228, 657)), '#fff5df', INK, 7)
    c.stroke(path((243, 661), (254, 678, 271, 682)), '#d8d8c4', 4)


def cup_and_latte(c):
    # Soft contact shadow and large saucer foreground.
    c.ellipse(754, 827, 196, 27, '#513c32', 25)
    c.oval(748, 808, 185, 37, '#eadbc4', INK, 7)
    c.oval(748, 800, 184, 34, '#fff2d8', INK, 7)
    c.ellipse(752, 801, 141, 23, '#c6b69b')
    c.stroke(path((601, 812), (657, 831, 798, 832, 879, 811)), '#fffbea', 5)
    # Ceramic handle, visible open hole to right.
    c.shape(path((877, 684), (925, 666, 958, 688, 953, 729),
                 (949, 764, 919, 782, 877, 777), (873, 756),
                 (907, 758, 927, 747, 928, 722), (930, 702, 913, 701, 885, 710)), '#fff5e1', INK, 8)
    c.stroke(path((913, 682), (945, 686, 949, 710)), '#ffffff', 5)
    # Belly and teal band; top elliptical rim stays wide and readable.
    c.shape(path((590, 675), (594, 733, 609, 785, 651, 802),
                 (699, 825, 801, 824, 844, 798), (881, 775, 893, 726, 895, 675)), '#fff4dd', INK, 9)
    c.shape(path((603, 733), (664, 762, 817, 765, 885, 732),
                 (881, 752, 877, 767, 870, 779), (812, 809, 680, 808, 626, 780),
                 (613, 765, 607, 750, 603, 733)), TEAL, None)
    c.shape(path((846, 712), (866, 698, 887, 692, 890, 689),
                 (885, 763, 866, 794, 835, 804), (814, 812, 786, 815, 759, 813),
                 (816, 791, 846, 755, 846, 712)), '#6c8b7b', None)
    c.shape(path((846, 747), (863, 743, 876, 738, 883, 735),
                 (879, 755, 876, 769, 869, 777), (848, 787, 826, 795, 801, 799),
                 (822, 787, 837, 765, 846, 747)), '#245c58', None)
    c.stroke(path((618, 711), (624, 735, 636, 749)), '#ffffff', 9)
    c.oval(743, 674, 154, 64, '#fff8e8', INK, 9)
    c.oval(743, 675, 139, 51, '#9e5c34', '#c39c72', 4)
    c.ellipse(743, 677, 131, 44, '#79452d')
    c.stroke(path((626, 661), (662, 633, 752, 630, 809, 644)), '#c78c50', 4)
    # Cream rosetta leaves in mirrored rows, with coffee-colored separation.
    for i in range(5):
        yy = 696 - i * 10
        spread = 94 - i * 13
        c.shape(path((746, yy + 9), (718, yy + 8, 746 - spread, yy + 2, 746 - spread, yy - 9),
                     (746 - spread + 7, yy - 22, 718, yy - 8, 746, yy + 9)), '#ffefcd', None)
        c.shape(path((746, yy + 9), (774, yy + 8, 746 + spread, yy + 2, 746 + spread, yy - 9),
                     (746 + spread - 7, yy - 22, 774, yy - 8, 746, yy + 9)), '#ffefcd', None)
    c.polygon(heart(746, 663, 43, 25), '#fff9e7')
    # Coffee notch emphasizes two heart lobes even in thumbnail view.
    c.shape(path((741, 644), (746, 648), (751, 644), (746, 654)), '#79452d', None)
    c.stroke(path((746, 675), (749, 695, 741, 713)), '#fff9e7', 6)
    # Crema bubbles are sparse, not distracting speckled noise.
    for x, y, r in ((624, 681, 2.5), (647, 697, 2), (858, 667, 3), (833, 701, 2.5)):
        c.ellipse(x, y, r, r * .6, '#d0a16c')


def pitcher_and_stream(c):
    # Pitcher handle behind paw: no detached prop.
    c.shape(path((661, 422), (621, 420, 610, 457, 635, 484),
                 (650, 498, 671, 491, 684, 475), (675, 460),
                 (656, 478, 639, 469, 640, 454), (641, 442, 649, 439, 664, 441)), '#b7c9c4', INK, 7)
    # Tipped brushed-steel jug with a clear projecting spout at (771, 508).
    jug = path((661, 394), (635, 436, 650, 485, 696, 504),
               (717, 516, 736, 518, 746, 508), (771, 508), (755, 483),
               (755, 469, 765, 450, 756, 433), (711, 407))
    c.shape(jug, '#b7c9c4', INK, 8)
    c.shape(path((661, 403), (649, 440, 661, 474, 688, 490),
                 (702, 501, 714, 503, 726, 502), (698, 471, 681, 438, 678, 411)), '#e4ede1', None)
    c.shape(path((741, 439), (747, 460, 738, 480, 727, 488),
                 (730, 503, 739, 504, 747, 501), (760, 503), (747, 482),
                 (754, 458, 754, 446, 741, 439)), '#7c9995', None)
    c.stroke(path((662, 429), (663, 456, 676, 471)), '#fbfff0', 7)
    # Open pitcher lip is an angled ellipse-like Bezier lens.
    c.shape(path((661, 394), (680, 379, 739, 407, 756, 433),
                 (751, 449, 681, 421, 661, 394)), '#697f7a', INK, 6)
    c.shape(path((674, 399), (694, 394, 733, 414, 744, 429),
                 (726, 426, 695, 417, 674, 399)), '#f8f7e5', None)
    # Forepaw grips actual handle, overlapping steel at left.
    c.shape(path((655, 465), (641, 450, 642, 433, 655, 429),
                 (667, 426, 677, 440, 679, 451), (691, 451, 699, 461, 692, 473),
                 (680, 491, 659, 490, 649, 479)), FUR, INK, 7)
    c.stroke(path((650, 443), (659, 441, 665, 453)), '#9a5b32', 4)
    c.stroke(path((655, 458), (665, 453, 675, 461)), '#9a5b32', 4)
    c.shape(path((657, 479), (670, 485, 680, 480, 687, 473),
                 (677, 490, 661, 490, 657, 479)), '#f7d7a4', None)
    # At 128px thumbnail size, retain a full-pixel milk core and warm dark edge.
    stream = path((770, 508), (779, 546, 757, 589, 748, 652))
    c.stroke(stream, '#8b6045', 12)
    c.stroke(stream, '#fffbea', 9)
    c.ellipse(748, 653, 8, 3.5, '#fff9e7')
    for x, y, r in ((786, 538, 3), (771, 574, 2.5), (758, 621, 2)):
        c.ellipse(x, y, r, r * 1.4, '#fffbea')
    # Careful wrist wiggle, two short arcs only.
    c.stroke(path((600, 437), (589, 451, 597, 467)), '#8f8066', 4)
    c.stroke(path((588, 428), (575, 451, 583, 472)), '#b09a79', 3)


def details(c):
    # Cup-steadying paw physically rests on left saucer lip.
    c.shape(path((558, 770), (575, 759, 589, 761, 597, 773),
                 (617, 768, 629, 778, 621, 789), (608, 805, 582, 808, 563, 796)), FUR, INK, 7)
    c.stroke(path((588, 778), (594, 785, 592, 795)), '#9a603b', 3.5)
    c.stroke(path((605, 778), (610, 784, 606, 795)), '#9a603b', 3.5)
    # Croissant on small far-left plate.
    c.ellipse(125, 836, 96, 14, '#73553a', 28)
    c.oval(125, 826, 95, 22, '#fff2d7', INK, 5)
    c.ellipse(125, 825, 76, 12, '#d7c8aa')
    c.shape(path((56, 816), (70, 775, 97, 766, 125, 773),
                 (154, 770, 177, 785, 191, 816), (170, 823, 153, 807, 147, 803),
                 (128, 817, 109, 817, 96, 803), (78, 821, 65, 826, 56, 816)), '#e8ae59', INK, 5)
    c.shape(path((91, 789), (111, 774, 139, 773, 157, 794),
                 (145, 815, 108, 819, 91, 789)), '#f4c97f', None)
    for pts in (path((93, 778), (87, 790, 95, 807)), path((115, 777), (109, 792, 120, 811)),
                path((138, 777), (137, 792, 147, 805)), path((161, 787), (156, 794, 159, 808))):
        c.stroke(pts, '#bb7b3c', 4)
    c.stroke(path((106, 780), (116, 776, 126, 780)), '#ffe1a0', 4)
    # Beans and center creases, hand-placed, no labels or glyphs.
    for x, y, angle in ((264, 837, -.4), (293, 824, .5), (322, 842, -.2), (941, 839, .45), (967, 816, -.6)):
        co, si = math.cos(angle), math.sin(angle)
        pts = [(x + 11*math.cos(t)*co - 7*math.sin(t)*si,
                y + 11*math.cos(t)*si + 7*math.sin(t)*co)
               for t in (i * math.pi / 16 for i in range(32))]
        c.shape(pts, '#88512f', INK, 3)
        crease = path((-7, 0), (-2, -5, 2, 5, 7, 0))
        c.stroke([(x + a*co - b*si, y + a*si + b*co) for a, b in crease], '#d3a06a', 2)
    c.polygon(heart(492, 841, 12, 8, -.2), '#fff5dc')
    c.ellipse(472, 838, 3, 2, '#fff5dc')
    c.ellipse(512, 844, 2, 1.5, '#fff5dc')
    # Steam stays pale and behind implied motion, away from stream.
    steam = '#c7b69d'
    c.stroke(path((671, 608), (646, 588, 682, 575, 672, 557), (665, 542, 652, 538, 661, 521)), steam, 4)
    c.stroke(path((829, 606), (810, 581, 839, 572, 839, 551)), steam, 4)
    c.stroke(heart(839, 534, 15, 17), steam, 3)


def main():
    canvas = Canvas()
    background(canvas)
    counter(canvas)
    shiba(canvas)
    cup_and_latte(canvas)
    pitcher_and_stream(canvas)
    details(canvas)
    output = Path(os.environ.get('MAKEFUN_OUTPUT_DIR', '/output'))
    output.mkdir(parents=True, exist_ok=True)
    target = output / 'entry.png'
    target.write_bytes(canvas.png())
    target.chmod(0o644)


if __name__ == '__main__':
    main()
