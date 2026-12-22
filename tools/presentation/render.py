"""Render the STIFF academic video. See README.md for sources and editing."""

import argparse
from bisect import bisect_right
import json
import math
import os
from functools import lru_cache
from pathlib import Path
import subprocess
import time

import imageio_ffmpeg
import resvg_py
import skia as sk

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ART = ROOT / "static/images"
MEDIA = ROOT / "static/videos"
FF = imageio_ffmpeg.get_ffmpeg_exe()
BOOK = json.loads((HERE / "storyboard.json").read_text(encoding="utf8"))
FPS, W, H = 30, 1920, 1080
INK, GREY, BLUE = 0xff14293C, 0xff40566A, 0xff146389
ORANGE, RUST, TEAL = 0xffEE6217, 0xffBC480D, 0xff087D7C
LINE, SNOW, WHITE, NIGHT = 0xffD5DFE6, 0xffEDF2F6, 0xffFFFFFF, 0xff0E2030
WARM, PALE = 0xffFF8E4C, 0xffBECDD9
TILT = {0: 0xff1F1F1F, 10: 0xff8B0003, 20: 0xffB55E01, 30: 0xff006401, 40: 0xff01008A,
        50: 0xff4B0081}  # line colors of the force graph in the paper
XY = sk.Rect.MakeXYWH
FILTER = sk.SamplingOptions(sk.FilterMode.kLinear)
FONT_PATH = Path(os.getenv("STIFF_FONTS", "C:/Windows/Fonts"))
FACES = [sk.Typeface.MakeFromFile(str(FONT_PATH / (f + ".ttf")))
         for f in ("segoeui", "seguisb", "segoeuib")]
if not all(FACES):
    raise RuntimeError("Set STIFF_FONTS to the folder containing the Segoe UI font files.")


def clamp(x):
    return min(1, max(0, x))


def faded(color, alpha):
    return round(255*clamp(alpha)) << 24 | color & 0xffffff


def smooth(x):
    x = clamp(x)
    return x*x*(3-2*x)


def ease(t, start=0, length=.65):
    return smooth((t-start)/length)


@lru_cache
def table(name):
    return json.loads((HERE / "art" / name).read_text(encoding="utf8"))


@lru_cache(maxsize=64)
def image(name):
    if name.startswith("@"):
        path = HERE / "art" / (name[1:] if "." in name else name[1:] + ".png")
    elif "/" in name:
        path = ART / "stiff" / name
    else:
        path = ART / name
    if path.suffix == ".svg":
        data = resvg_py.svg_to_bytes(svg_path=str(path), width=1100)
    else:
        data = path.read_bytes()
    return sk.Image.MakeFromEncoded(data).makeRasterImage()


@lru_cache(maxsize=200)
def font(size, weight):
    f = sk.Font(FACES[weight], size)
    f.setSubpixel(True)
    f.setEdging(sk.Font.Edging.kAntiAlias)
    return f


class Footage:
    """Read only the video range needed for a shot, in presentation time."""
    def __init__(self, source, preview, t):
        name, start, speed = source
        self.name = name
        self.w, self.h = {"assembly": (1280, 800), "twin": (1280, 560)}.get(
            name.split("/")[0], (1920, 1080))
        seek = start + (t*speed if preview else 0)
        filters = f"setpts=(PTS-STARTPTS)/{speed},fps={FPS}"
        if name.startswith("learning/"):
            filters += ",scale=in_color_matrix=bt709"
        args = [FF, "-v", "error", "-nostdin", "-threads", "4", "-ss", str(seek),
                "-i", str(MEDIA / name), "-an", "-filter_threads", "2", "-vf", filters,
                "-pix_fmt", "bgra", "-threads", "1", "-f", "rawvideo", "pipe:1"]
        self.proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def frame(self):
        raw = self.proc.stdout.read(self.w * self.h * 4)
        if len(raw) != self.w * self.h * 4:
            raise ValueError(f"Video ended early or could not decode {self.name}")
        return sk.Image.frombytes(raw, (self.w, self.h), sk.kBGRA_8888_ColorType,
                                  sk.kOpaque_AlphaType)

    def close(self):
        self.proc.terminate()
        self.proc.stdout.close()
        self.proc.wait()


class Frame:
    def __init__(self):
        self.pixels = bytearray(W*H*4)
        info = sk.ImageInfo.Make(W, H, sk.kBGRA_8888_ColorType, sk.kOpaque_AlphaType)
        self.surface = sk.Surface.MakeRasterDirect(info, self.pixels)
        self.c = self.surface.getCanvas()

    def rect(self, x, y, w, h, color):
        self.c.drawRect(XY(x, y, w, h), sk.Paint(Color=color))

    def line(self, x, y, u, v, color=LINE, stroke=2):
        self.c.drawLine(x, y, u, v, sk.Paint(AntiAlias=True, Color=color, StrokeWidth=stroke))

    def dot(self, x, y, r, color):
        self.c.drawCircle(x, y, r, sk.Paint(AntiAlias=True, Color=color))

    def txt(self, value, x, y, size, weight=1, color=INK, align=0, limit=None):
        # y is the first baseline; align = 0 left, .5 center or 1 right.
        lines = str(value).splitlines()
        face = font(size, weight)
        width = max(face.measureText(s) for s in lines)
        if limit and width > limit:
            size = math.floor(size*limit/width)
            face = font(size, weight)
        for i, s in enumerate(lines):
            left = x - align*face.measureText(s)
            base = y + i*size*1.16
            if left < 0 or left + face.measureText(s) > W or base > H:
                raise ValueError(f"Text outside frame: {s}")
            self.c.drawString(s, left, base, face, sk.Paint(AntiAlias=True, Color=color))

    def picture(self, src, x, y, w, h, *, crop=None, cover=False, alpha=1, zoom=1, focus=.5):
        if alpha <= 0:
            return
        im = image(src) if isinstance(src, str) else src
        sx, sy, sw, sh = crop or (0, 0, im.width(), im.height())
        factor = (max if cover else min)(w/sw, h/sh)*zoom
        dw, dh = sw*factor, sh*factor
        bounds = XY(x + (w-dw)*focus, y + (h-dh)/2, dw, dh)
        self.c.save()
        self.c.clipRect(XY(x, y, w, h))
        self.c.drawImageRect(im, XY(sx, sy, sw, sh), bounds, FILTER, sk.Paint(Alphaf=alpha))
        self.c.restore()

    def logos(self):
        logos = [(name, image(name).width()*h/image(name).height(), h)
                 for name, h in BOOK["logos"]]
        gap = (W-256-sum(w for _, w, _ in logos))/(len(logos)-1)
        x = 128
        self.line(96, 884, 1824, 884)
        for name, w, h in logos:
            self.picture(name, x, 980-h/2, w, h)
            x += w+gap

    def chapter(self, d, dark=False, header=True):
        self.rect(92, 82, 64, 6, ORANGE)
        self.txt(d["chapter"].upper(), 178, 94, 29, 2, WARM if dark else RUST)
        if header:
            self.txt(d["heading"], 88, 185, 66, 2, WHITE if dark else INK, limit=1740)
            self.picture("stiff_logo.png", 1634, 44, 74, 74)
            self.txt("STIFF", 1720, 96, 40, 2, WHITE if dark else INK)

    def title(self, d, t):
        short, name, subtitle = BOOK["title"].split(": ")
        self.picture("stiff_logo.png", 82, 86, 124, 124)
        self.txt(short, 227, 185, 103, 2)
        self.txt(name.replace(" Interactive ", "\nInteractive "), 90, 313, 52, 2, limit=584)
        self.txt(subtitle.replace(" and ", "\nand "), 92, 490, 49, 1, RUST)
        self.rect(93, 590, 108, 6, ORANGE)
        for n, line in enumerate(BOOK["authors"]):
            self.txt(line, 92, 645+43*n, 32, 1, GREY)
        self.picture(d["figure"], 681, 60, 1181, 775)
        self.logos()

    def question(self, d, t):
        self.c.clear(NIGHT)
        self.picture(d["photo"], 846, 0, 1074, H, cover=True, zoom=1+.055*t/d["seconds"])
        self.chapter(d, True, False)
        self.txt(d["heading"], 88, 402, 76, 2, WHITE, limit=710)
        self.rect(94, 678, 550*ease(t, .4), 3, ORANGE)
        if t > 1.25:
            self.txt(d["note"], 92, 758, 40, 1, PALE, limit=686)

    def sections(self, d, t):
        self.chapter(d)
        for i, (name, label) in enumerate(zip(d["images"], d["labels"])):
            x = 62 + i*606
            a = ease(t, .85*i, .8)
            self.picture(name, x, 258+36*(1-a), 582, 580, alpha=a, zoom=[1.22, 1.22, 1][i])
            if a > .4:
                self.rect(x+12, 859, 558*a, 4, ORANGE if i == 2 else LINE)
                self.txt(label, x+291, 933, 36, 1, INK, .5, 555)

    def assembly(self, d, t):
        self.chapter(d, header=False)
        self.txt(d["heading"], 90, 284, 60, 2, limit=530)
        self.picture(self.media[0], 650, 115, 1220, 850)
        for i, (start, step) in enumerate(d["steps"]):
            y = 500 + 102*i
            if i:
                self.line(107, y-109, 107, y-12, ORANGE if t >= start else LINE, 4)
            self.dot(107, y-11, 11, ORANGE if t >= start else LINE)
            self.txt(step, 146, y, 36, 1, INK if t >= start else 0xff8494A2, limit=476)
        self.txt("CAD animation  /  2×", 92, 975, 29, 1, GREY)

    def probe(self, d, t):
        self.chapter(d)
        angles = d["angles"]
        step = (d["seconds"]-1) / len(angles)
        index = min(len(angles)-1, int(t/step))
        self.picture(d["images"].format(angle=angles[index]), 94, 232, 1732, 662)
        self.txt(d["note"], 145, 991, 36, 1, GREY)
        for i, angle in enumerate(angles):
            x = 780+181*i
            if i:
                self.line(x-132, 978, x-49, 978, ORANGE if i <= index else LINE, 4)
            on = i == index
            self.txt(f"{angle}°", x, 993, 47 if on else 35, 2, RUST if on else GREY, .5)

    def comparison(self, d, t):
        self.chapter(d)
        self.txt(d["note"], 92, 257, 35, 1, GREY)
        for i, (img, label) in enumerate(zip(d["images"], d["labels"])):
            x = 94+i*585
            self.picture(img, x, 304, 562, 292)
            self.txt(label, x+281, 656, 38, 2, RUST if i == 2 else INK, .5)
            for j, (title, unit, values) in enumerate(d["metrics"]):
                y = 709 + 154*j
                val = values[i]
                self.txt(title, x, y+35, 28, 1, GREY)
                number = f"{val:.3f}" if j == 0 else f"{val:.2f}"
                self.txt(f"{number} {unit}", x+560, y+35, 31, 2, INK, 1)
                self.rect(x, y+63, 560, 22, SNOW)
                self.rect(x, y+63, 560*val/max(values)*ease(t, .5+j*.8, 1.2), 22,
                          ORANGE if i == 2 else BLUE)

    def model(self, d, t):
        self.chapter(d)
        x, y, w, h = 181, 865, 984, 511
        self.txt("Normal force (N)", x, 289, 33, 1, GREY)
        for tick in range(0, 26, 5):
            v = y-tick*h/25
            self.line(x, v, x+w, v)
            self.txt(tick, x-27, v+10, 28, 1, GREY, 1)
        for tick in range(0, 21, 5):
            self.txt(tick, x+w*tick/20, y+44, 28, 1, GREY, .5)
        self.txt("Probe travel (mm)", x+w/2, y+114, 33, 1, GREY, .5)
        for j, (angle, linear, quad) in enumerate(d["curves"]):
            col = [BLUE, TEAL, ORANGE][j]
            path = sk.Path()
            path.moveTo(x, y)
            for i in range(1, 201):
                z = i/10 * ease(t, .28*j, 2.5)
                u, v = x+w*z/20, y-(linear*z+quad*z*z)*h/25
                path.lineTo(u, v)
            self.c.drawPath(path, sk.Paint(AntiAlias=True, StrokeWidth=7, Color=col,
                                           Style=sk.Paint.kStroke_Style))
            self.dot(u, v, 10, col)
            if t > 2.5 + .28*j:
                self.txt(str(angle)+"°", u+24, v+12, 32, 2, col)
        self.picture("@m2", 1263, 253, 575, 423)
        self.txt(d["score"], 1554, 817, 106, 2, RUST, .5)
        self.txt(d["note"], 1554, 886, 34, 1, INK, .5)
        self.txt("10° to 40°", 1554, 937, 30, 1, GREY, .5)

    def twin(self, d, t):
        self.chapter(d)
        self.picture(self.media[0], 254, 219, 1412, 618)
        for i, (label, use) in enumerate(zip(d["labels"], d["uses"])):
            x = 378+582*i
            self.rect(x-262, 880, 524, 4, ORANGE if i == 0 else LINE)
            self.txt(label, x, 945, 38, 2, INK, .5)
            self.txt(use, x, 998, 32, 1, GREY, .5)
        self.txt("0.5×", 1710, 825, 31, 1, GREY)

    def pull(self, d, t):
        self.chapter(d)
        for i, (name, label) in enumerate(zip(d["images"], d["labels"])):
            x = 88+440*i
            a = ease(t, .9*i, .5)
            self.picture(name, x, 315, 422, 422, alpha=.22+.78*a)
            self.rect(x, 737, 422*a, 7, ORANGE)
            self.txt(label, x+211, 812, 39, 2, INK if a > .5 else GREY, .5)
        self.txt(d["note"], W/2, 974, 36, 1, GREY, .5)

    def forces(self, d, t):
        self.chapter(d)
        x, y, w, h = 181, 868, 960, 560
        now = 2.45*clamp((t-.5)/6.2)  # seconds on the time axis
        across, up = lambda s: x+w*s/2.5, lambda f: y-h*f/80
        self.txt("Force (N)", x, 274, 33, 1, GREY)
        for tick in range(0, 81, 20):
            self.line(x, up(tick), x+w, up(tick))
            self.txt(tick, x-27, up(tick)+10, 28, 1, GREY, 1)
        for tick in range(6):
            self.txt(f"{tick/2:.1f}", across(tick/2), y+44, 28, 1, GREY, .5)
        self.txt("Time (s)", x+w, y+118, 33, 1, GREY, 1)
        for name, start, end in d["phases"]:
            col = ORANGE if now > start else 0xffA9B7C2
            for u in (start, end):
                self.line(across(u), y+62, across(u), y+76, col, 4)
            self.line(across(start), y+76, across(end), y+76, col, 4)
            self.txt(name, across((start+end)/2), y+118, 33, 1, INK if now > start else GREY, .5)

        curves = [(kind, int(angle), c["t"], c["F"]) for kind in ("gripping", "holding")
                  for angle, c in table(d["data"])[kind].items()]
        tips = {}
        for kind, angle, times, values in curves:
            n = bisect_right(times, now)
            if 0 < n < len(times):
                part = (now-times[n-1])/(times[n]-times[n-1])
                tips[kind, angle] = values[n-1]+(values[n]-values[n-1])*part
        if tips:
            self.line(across(now), y, across(now), up(max(tips.values())), 0xff8494A2)

        solid = sk.Paint(AntiAlias=True, Style=sk.Paint.kStroke_Style, StrokeWidth=7,
                         StrokeJoin=sk.Paint.kRound_Join, Color=INK)
        dashed = sk.Paint(solid)
        dashed.setStrokeWidth(4)
        dashed.setPathEffect(sk.DashPathEffect.Make([15, 9], 0))
        for i, (name, paint) in enumerate((("Holding force", solid), ("Gripping force", dashed))):
            self.c.drawPath(sk.Path().moveTo(x+30, 336+49*i).lineTo(x+112, 336+49*i), paint)
            self.txt(name, x+132, 347+49*i, 31, 1, INK)
        for kind, angle, times, values in curves:
            col, holding = TILT[angle], kind == "holding"
            paint, tip = solid if holding else dashed, tips.get((kind, angle))
            path = sk.Path().moveTo(across(times[0]), up(values[0]))
            for s, f in zip(times[1:bisect_right(times, now)], values[1:]):
                path.lineTo(across(s), up(f))
            if tip is not None:
                path.lineTo(across(now), up(tip))
            paint.setColor(faded(col, 1 if holding else .72))
            self.c.drawPath(path, paint)
            if tip is not None:
                self.dot(across(now), up(tip), 9 if holding else 6, col)
            peak = max(values)
            start = times[values.index(peak)]
            if holding and now > start:
                a = clamp((now-start)/.16)
                self.line(across(start), up(peak), across(2.33), up(peak), faded(col, .5*a))
                self.txt(f"{angle}°", across(2.35), up(peak)+11, 33, 2, faded(col, a))

        for i, (angle, photo) in enumerate(d["images"]):
            v, a = 264+206*i, .22+.78*ease(t, 1.9+.35*i, .6)
            self.picture(photo, 1288, v, 540, 192, cover=True, alpha=a)
            self.rect(1288, v+142, 92, 50, faded(TILT[angle], a))
            self.txt(f"{angle}°", 1336, v+179, 33, 2, WHITE, .5)
        self.txt(d["note"], 1828, y+118, 31, 1, GREY, 1)

    def bars(self, chart, labels, x, top, w, dy, t):
        name, unit, values = chart
        self.txt(name + " (" + unit + ")", x, top, 38, 2, INK)
        for i, (label, val) in enumerate(zip(labels, values)):
            y = top + 66 + i*dy
            highlight = label == "STIFF"
            self.txt(label, x, y+11, 31, 2 if highlight else 1, INK if highlight else GREY)
            bx = x + 142
            length = (x+w-bx-133)*val/max(values)*ease(t, i*.12, 1.05)
            self.rect(bx, y-19, length, 38, ORANGE if highlight else 0xff6489A1)
            if t >= i*.12+1.02:
                self.txt(f"{val:.2f}", bx+16+length, y+11, 32, 2, INK)

    def results(self, d, t):
        self.c.clear(NIGHT)
        self.chapter(d, dark=True)
        rows = [(692+75*i, name, name == "STIFF") for i, name in enumerate(d["labels"])]
        self.rect(68, rows[-1][0]-36, 1784, 72, 0xff1A3245)
        self.txt("Finger", 92, 645, 28, 1, PALE)
        for y, name, stiff in rows:
            self.txt(name, 92, y+11, 30, 2 if stiff else 1, WHITE if stiff else PALE)
        for n, part in enumerate(d["ranges"]):
            x, s = 330+777*n, t-.3-3.4*n
            a = ease(s, 0, .6)
            self.picture(part["photo"], x, 230, 721, 250, cover=True, alpha=.2+.8*a)
            self.txt(part["angles"], x, 539, 42, 2, faded(WARM, .35+.65*a))
            self.txt(part["text"], x, 585, 28, 1, faded(WHITE, a))
            for i, name in enumerate(d["charts"]):
                u = x+371*i
                top = max(max(p["values"][i]) for p in d["ranges"])  # one scale for both ranges
                self.txt(name, u, 645, 28, 1, faded(PALE, .35+.65*a))
                for j, (y, _, stiff) in enumerate(rows):
                    val, start = part["values"][i][j], .45+.3*i+.1*j
                    length = 238*val/top*ease(s, start, 1)
                    self.rect(u, y-18, length, 36, ORANGE if stiff else 0xff88A8BC)
                    if s >= start+.97:
                        self.txt(f"{val:.2f}", u+13+length, y+11, 30, 2, WHITE)

    def teleoperation(self, d, t):
        self.chapter(d, header=False)
        self.txt(d["heading"], 88, 278, 66, 2, limit=520)
        for i, (count, label) in enumerate(d["labels"]):
            self.txt(count, 92, 516+i*145, 67, 2, RUST)
            self.txt(label, 94, 562+i*145, 32, 1, GREY)
        for i in range(9):
            row, col = divmod(i, 3)
            x, y = 633+402*col, 124+273*row
            a = ease(t, i*.57, .45)
            self.picture(d["image"], x, y, 394, 265,
                         crop=(col*378, row*252, 368, 244), alpha=.13+.87*a)

    def sensing(self, d, t):
        self.chapter(d)
        self.picture(d["images"][0], 66, 245, 895, 648, zoom=1+.04*t/d["seconds"])
        self.picture(d["images"][1], 1004, 226, 816, 681, crop=(1078, 0, 722, 598))
        for x, name in zip([510, 1412], d["labels"]):
            self.txt(name, x, 958, 42, 2, INK, .5)

    def operators(self, d, t):
        self.chapter(d)
        self.txt(d["note"], 94, 262, 36, 1, RUST)
        self.picture(d["image"], 93, 330, 921, 612)
        self.txt("STIFF (top) and classic Fin-Ray (bottom)", 554, 998, 30, 1, GREY, .5)
        for i, chart in enumerate(d["charts"]):
            self.bars(chart, d["labels"], 1091, 386+i*353, 739, 77, t-.55*i)

    def policy(self, d, t):
        self.c.clear(NIGHT)
        self.chapter(d, True, False)
        self.txt(d["heading"], 90, 290, 74, 2, WHITE, limit=719)
        self.picture(self.media[0], 845, 0, 1075, H, cover=True, focus=.19)
        for i, (title, detail) in enumerate(d["labels"]):
            y = 568+210*i
            self.line(92, y-59, 92+624*ease(t, .5+i*2), y-59, ORANGE, 4)
            self.txt(title, 92, y+8, 45, 2, WHITE)
            self.txt(detail, 92, y+70, 37, 1, PALE)

    def examples(self, d, t):
        self.chapter(d)
        n = len(self.media)
        w = (1740-24*(n-1))/n
        for i, (frame, name) in enumerate(zip(self.media, d["labels"])):
            x = 90+i*(w+24)
            self.picture(frame, x, 235, w, 624, cover=True, focus=.16 if n == 3 else .23)
            self.rect(x, 859, w, 6, ORANGE if name != "Rigid" else BLUE)
            self.txt(name, x+w/2, 932, 42, 2, INK, .5)
            if "outcomes" in d and t > d["seconds"]*.76:
                self.txt(d["outcomes"][i], x+w/2, 994, 37, 1, GREY, .5)

    def rates(self, d, t):
        self.c.clear(NIGHT)
        self.chapter(d, dark=True)
        rows = [(686+94*i, name, name == "STIFF") for i, name in enumerate(d["labels"])]
        self.rect(68, rows[-1][0]-45, 1784, 90, 0xff1A3245)
        for y, name, stiff in rows:
            self.txt(name, 92, y+12, 35, 2 if stiff else 1, WHITE if stiff else PALE)
        for n, (name, photo, values) in enumerate(d["objects"]):
            x, s = 262+257*n + (30 if photo is None else 0), t-.3-.5*n
            a = ease(s, 0, .6)
            if photo:
                self.picture(photo, x, 240, 234, 270, cover=True, alpha=.2+.8*a)
            else:
                self.line(x-28, 240, x-28, 925, 0xff39536A)
                self.txt(f"{values[-1]}%", x-4, 418, 122, 2, faded(WARM, a))
                self.txt("STIFF", x, 480, 36, 2, faded(WHITE, a))
            self.txt(name, x, 573, 36, 2, faded(WHITE, .35+.65*a))
            for i, (y, _, stiff) in enumerate(rows):
                start = .35+.12*i
                if values[i] is None:
                    self.txt("N/A", x, y+12, 33, 1, faded(PALE, ease(s, start, .5)))
                    continue
                length = 126*values[i]/100*ease(s, start, 1)
                self.rect(x, y-22, length, 44, ORANGE if stiff else 0xff88A8BC)
                if s >= start+.97:
                    self.txt(f"{values[i]}%", x+12+length, y+12, 33, 2, WHITE)
        self.txt(d["note"], 92, 1000, 32, 1, PALE)

    def close(self, d, t):
        self.picture("stiff_logo.png", 88, 105, 112, 112)
        self.txt("STIFF", 220, 193, 90, 2)
        self.txt(d["heading"], 87, 360, 72, 2, INK, limit=957)
        self.rect(93, 534, 696*ease(t, 0, .9), 5, ORANGE)
        self.txt(BOOK["url"], 92, 621, 48, 1, RUST)
        self.picture(d["image"], 1052, 34, 850, 785)
        self.txt(d["note"], 92, 831, 32, 1, GREY)
        self.logos()

    def draw(self, d, t, streams):
        self.c.clear(WHITE)
        self.media = [stream.frame() for stream in streams]
        style = {"banana":"examples", "trials":"examples"}
        getattr(self, style.get(d["id"], d["id"]))(d, t)


def timestamp(seconds):
    ms = round(seconds*1000)
    return f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02}.{ms%1000:03}"


def render(preview, selected):
    folder = ROOT / "tmp/film" if preview or selected else MEDIA
    folder.mkdir(parents=True, exist_ok=True)
    output = folder / "stiff-presentation.mp4"
    shots = [d for d in BOOK["scenes"] if not selected or d["id"] in selected]
    if not shots:
        raise ValueError("Check scene IDs in storyboard.json")
    total = sum(round(d["seconds"]*FPS) for d in shots)
    frame, elapsed, cues = Frame(), 0, ["WEBVTT", ""]
    if not preview:
        args = [FF, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgra",
                "-s", f"{W}x{H}", "-r", str(FPS), "-i", "pipe:0", "-an",
                "-vf", "scale=out_color_matrix=bt709:out_range=limited,format=yuv420p",
                "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-g", "60",
                "-metadata", "title="+BOOK["title"], "-movflags", "+faststart",
                str(output.with_suffix(".part.mp4"))]
        encoder = subprocess.Popen(args, stdin=subprocess.PIPE)
    start = time.monotonic()
    try:
        for n, d in enumerate(shots):
            count = round(d["seconds"]*FPS)
            print(timestamp(elapsed/FPS), d["id"], round(time.monotonic()-start, 1), flush=True)
            cues.extend([f"{timestamp(elapsed/FPS)} --> {timestamp((elapsed+count)/FPS)}",
                         d["caption"], ""])
            sources = d.get("videos", [d["video"]] if "video" in d else [])
            sample = int(count*.8)
            streams = [Footage(x, preview, sample/FPS) for x in sources]
            old = frame.surface.makeImageSnapshot() if n and not preview else None
            try:
                for i in ([sample] if preview else range(count)):
                    frame.draw(d, i/FPS, streams)
                    if old and i < 11:
                        frame.picture(old, 0, 0, W, H, alpha=1-smooth((i+1)/11))
                    if d["id"] not in ("title", "close"):
                        frame.rect(0, H-7, W*(elapsed+i)/total, 7, ORANGE)
                    if preview:
                        path = folder / (d["id"]+".png")
                        frame.surface.makeImageSnapshot().save(str(path))
                    else:
                        if d["id"] == "title" and i == 0:
                            frame.surface.makeImageSnapshot().save(
                                str(folder/"stiff-presentation.jpg"), sk.kJPEG, 95)
                        encoder.stdin.write(frame.pixels)
            finally:
                for stream in streams:
                    stream.close()
            elapsed += count
    finally:
        if not preview:
            encoder.stdin.close()
            if encoder.wait():
                raise RuntimeError("FFmpeg failed")
    if not preview:
        output.with_suffix(".part.mp4").replace(output)
        output.with_suffix(".vtt").write_text("\n".join(cues), encoding="utf8")
    print("Duration", timestamp(total/FPS), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview", action="store_true", help="Render one PNG per scene")
    parser.add_argument("--only", nargs="+", help="Render a subset to tmp/film")
    args = parser.parse_args()
    render(args.preview, args.only)
