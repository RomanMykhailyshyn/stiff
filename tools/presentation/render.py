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
import wave

import imageio_ffmpeg
import resvg_py
import skia as sk

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ART = ROOT / "static/images"
MEDIA = ROOT / "static/videos"
FF = imageio_ffmpeg.get_ffmpeg_exe()
BOOK = json.loads((HERE / "storyboard.json").read_text(encoding="utf8"))
RATE = 48000  # audio samples per second
ROOM = f"anoisesrc=color=pink:amplitude=0.0016:sample_rate={RATE}:seed=7"  # faint room tone, no dead silence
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

    def speed(self, source, x, y):
        """Playback speed of robot footage in the corner of its picture."""
        rate = source[2]
        label = "1× speed (real time)" if rate == 1 else f"{rate:g}× speed"
        box = sk.RRect.MakeRectXY(XY(x+18, y+18, font(30, 1).measureText(label)+32, 50), 7, 7)
        self.c.drawRRect(box, sk.Paint(AntiAlias=True, Color=faded(NIGHT, .82)))
        self.txt(label, x+34, y+53, 30, 1, WHITE)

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
        a = ease(t, d["reveal"][0], .4) if "reveal" in d else t > 1.25
        self.txt(d["note"], 92, 758, 40, 1, faded(PALE, a), limit=686)

    def sections(self, d, t):
        self.chapter(d)
        for i, (name, label) in enumerate(zip(d["images"], d["labels"])):
            x = 62 + i*606
            a = ease(t, d["reveal"][i], .8)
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
                self.rect(x, y+63, 560*val/max(values)*ease(t, d["reveal"][j], 1.2), 22,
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
        a = ease(t, d["reveal"][0], .5) if "reveal" in d else 1
        self.txt(d["score"], 1554, 817, 106, 2, faded(RUST, a), .5)
        self.txt(d["note"], 1554, 886, 34, 1, faded(INK, a), .5)
        self.txt("10° to 40°", 1554, 937, 30, 1, faded(GREY, a), .5)

    def twin(self, d, t):
        self.chapter(d)
        self.picture(self.media[0], 254, 219, 1412, 618)
        for i, (label, use) in enumerate(zip(d["labels"], d["uses"])):
            x, a = 378+582*i, ease(t, d["reveal"][i], .5) if "reveal" in d else 1
            self.rect(x-262, 880, 524, 4, ORANGE if i == 0 else LINE)
            self.txt(label, x, 945, 38, 2, faded(INK, a), .5)
            self.txt(use, x, 998, 32, 1, faded(GREY, a), .5)
        self.txt("0.5×", 1710, 825, 31, 1, GREY)

    def pull(self, d, t):
        self.chapter(d)
        for i, (name, label) in enumerate(zip(d["images"], d["labels"])):
            x = 88+440*i
            a = ease(t, d["reveal"][i], .5)
            self.picture(name, x, 315, 422, 422, alpha=.22+.78*a)
            self.rect(x, 737, 422*a, 7, ORANGE)
            self.txt(label, x+211, 812, 39, 2, INK if a > .5 else GREY, .5)
        self.txt(d["note"], W/2, 974, 36, 1, GREY, .5)

    def forces(self, d, t):
        self.chapter(d)
        x, y, w, h = 181, 868, 960, 560
        now = 2.45*clamp((t-.5)/d["sweep"])  # seconds on the time axis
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
            x, s = 330+777*n, t-.3-d["gap"]*n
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
        for i, (chart, start) in enumerate(zip(d["charts"], d["reveal"])):
            shown = ease(t, start-.4, .4) if start > 1 else 1  # a chart that comes later fades in
            self.c.saveLayerAlpha(None, round(255*shown))
            self.bars(chart, d["labels"], 1091, 386+i*353, 739, 77, t-start)
            self.c.restore()

    def policy(self, d, t):
        self.c.clear(NIGHT)
        self.chapter(d, True, False)
        self.txt(d["heading"], 90, 290, 74, 2, WHITE, limit=719)
        self.picture(self.media[0], 845, 0, 1075, H, cover=True, focus=.19)
        self.speed(d["video"], 845, 0)
        for i, (title, detail) in enumerate(d["labels"]):
            y = 568+210*i
            self.line(92, y-59, 92+624*ease(t, .5+i*2), y-59, ORANGE, 4)
            self.txt(title, 92, y+8, 45, 2, WHITE)
            self.txt(detail, 92, y+70, 37, 1, PALE)

    def path(self, points, color, start, t, alpha=1):
        """Arrow along a cubic curve that grows from `start`; then dots travel along it."""
        x, y, a, b, m, n, u, v = points
        size = math.hypot(u-m, v-n)
        dx, dy = (u-m)/size, (v-n)/size
        tip = (u-24*dx, v-24*dy)
        whole = sk.PathMeasure(sk.Path().moveTo(x, y).cubicTo(a, b, m-24*dx, n-24*dy, *tip), False)
        grown, size = ease(t, start, .7), whole.getLength()
        if grown <= 0 or alpha <= 0:
            return
        part = sk.Path()
        whole.getSegment(0, size*grown, part, True)
        self.c.drawPath(part, sk.Paint(AntiAlias=True, Style=sk.Paint.kStroke_Style, StrokeWidth=8,
                                       StrokeCap=sk.Paint.kRound_Cap, Color=faded(color, alpha)))
        if grown < 1:
            return
        head = sk.Path().moveTo(tip[0]-2*dx-15*dy, tip[1]-2*dy+15*dx).lineTo(u, v)
        head.lineTo(tip[0]-2*dx+15*dy, tip[1]-2*dy-15*dx).close()
        self.c.drawPath(head, sk.Paint(AntiAlias=True, Color=faded(color, alpha)))
        n, period = max(1, round(size/110)), size/190
        for i in range(n):
            turn = (t-start-.7)/period-i/n
            if turn > 0:
                at, _ = whole.getPosTan(size*(turn % 1))
                show = clamp((alpha-.3)/.7)*clamp(6*min(turn % 1, 1-turn % 1))
                self.dot(at.x(), at.y(), 11, faded(WHITE, show))
                self.dot(at.x(), at.y(), 7.5, faded(color, show))

    def straight(self, x, y, u, v, color, start, t, alpha=1):
        self.path((x, y, x+(u-x)/3, y+(v-y)/3, x+(u-x)*2/3, y+(v-y)*2/3, u, v), color, start, t, alpha)

    def view(self, name, label, x, y, alpha):
        """Camera picture on a white card with its name below."""
        if alpha <= 0:
            return
        w, h = 200, 186
        self.c.saveLayerAlpha(None, round(255*alpha))
        frame = sk.RRect.MakeRectXY(XY(x-w/2, y-h/2, w, h), 14, 14)
        self.c.drawRRect(frame, sk.Paint(AntiAlias=True, Color=0x6615273A,
                                         MaskFilter=sk.MaskFilter.MakeBlur(sk.kNormal_BlurStyle, 8)))
        self.c.drawRRect(frame, sk.Paint(AntiAlias=True, Color=WHITE))
        self.c.save()
        self.c.clipRRect(sk.RRect.MakeRectXY(XY(x-w/2+5, y-h/2+5, w-10, 142), 10, 10), True)
        self.picture(name, x-w/2+5, y-h/2+5, w-10, 142, cover=True)
        self.c.restore()
        self.txt(label, x, y+h/2-10, 28, 2, faded(INK, alpha), .5)
        self.c.restore()

    def network(self, d, t):
        self.chapter(d)
        shown, switch = d["reveal"], d["switch"]  # inputs of training, observations, decoder; start of deployment
        on = 1-.88*ease(t, switch, .8)  # the z-style encoder is only used in training
        mid, rows, left = 600, (322, 590, 860), 180
        style, prior, look, act, out = 500, 752, 1020, 1368, 1704  # centers from left to right

        def label(value, x, y, alpha):
            for i, line in enumerate(value.splitlines()):
                self.txt(line, x, y+40*i, 34, 2, faded(INK, alpha), .5)

        def gripper(x, y, w, poses):
            for dx, dy, alpha in poses:
                self.picture("@act_gripper", x+dx-w/2, y+dy-w*.46, w, w*.92, alpha=alpha)

        # training: three inputs of the z-style encoder, one after the other
        for i, name in enumerate(d["inputs"]):
            a = ease(t, shown[i], .6)
            y = rows[i]+24*(1-a)
            if i:
                self.picture(("@act_arm", "@act_object")[i-1], left-106, y-86, 212, 160, alpha=a*on)
            else:
                gripper(left, y-8, 148, ((-52, 36, .26*a*on), (-6, 10, .46*a*on), (42, -18, a*on)))
            label(name, left, rows[i]+118, a*on)
        w, h = 238, 238*990/1052
        a = ease(t, .1, .6)*on
        self.picture("@act_style_0", style-w/2, mid-h/2, w, h, alpha=a)
        for i in range(3):
            self.picture(f"@act_style_{i+1}", style-w/2, mid-h/2, w, h, alpha=ease(t, shown[i]+1, .5)*on)
        label(d["blocks"][0], style+14, mid+h/2+46, a)
        self.path((306, 318, 390, 318, 446, 360, 452, 474), ORANGE, shown[0]+.3, t, on)
        self.straight(304, mid, style-w/2-10, mid, ORANGE, shown[1]+.3, t, on)
        self.path((306, 862, 372, 862, 404, 800, 414, 700), ORANGE, shown[2]+.3, t, on)

        # latent variable: from the encoder in training, sampled from the normal distribution in deployment
        z = shown[3]
        a = ease(t, z-.1, .6)
        self.picture("@act_normal", prior-94, mid-196, 188, 150, alpha=a)
        self.picture("@act_prior.png", prior-92, mid+34, 184, 46, alpha=a)
        self.straight(style+w/2+14, mid, look-132, mid, INK, z, t, 1-ease(t, switch, .8))
        self.straight(prior-60, mid, look-132, mid, INK, z, t, ease(t, switch, .8))

        # observation encoder: z, three camera views and the joint states
        w, h = 232, 232*989/854
        self.picture("@act_observation_0", look-w/2, mid-h/2, w, h, alpha=ease(t, z-.3, .6))
        self.picture("@act_observation_1", look-w/2, mid-h/2, w, h, alpha=ease(t, z+.8, .5))
        self.picture("@act_observation_2", look-w/2, mid-h/2, w, h, alpha=ease(t, shown[4]+1, .5))
        label(d["blocks"][1], look, mid+h/2+37, ease(t, z-.3, .6))
        places = ((look-112, 312), (look+112, 312), (look-160, 910))
        for i, ((name, title), (x, y)) in enumerate(zip(d["views"], places)):
            a = ease(t, shown[4]-.1+.18*i, .6)
            self.view(name, title, x, y+20*(1-a), a)
        a = ease(t, shown[4]+.44, .6)
        self.picture("@act_arm", look+48, 818+20*(1-a), 180, 136, alpha=a)
        label(d["inputs"][1], look+138, 988, a)
        s = shown[4]+.5
        self.straight(look-64, 416, look-64, 470, BLUE, s, t)
        self.straight(look+86, 416, look+86, 482, BLUE, s, t)
        self.path((look-146, 808, look-146, 760, look-132, 726, look-100, 696), BLUE, s+.2, t)
        self.path((look+140, 808, look+140, 760, look+132, 726, look+100, 696), BLUE, s+.2, t)

        # decoder and predicted actions: the gripper moves and leaves earlier poses behind
        s = shown[5]
        w, h = 212, 212*990/1052
        self.straight(look+130, mid, act-w/2-10, mid, INK, s-.4, t)
        a = ease(t, s-.1, .6)
        self.picture("@act_decoder", act-w/2, mid-h/2, w, h, alpha=a)
        label(d["blocks"][2], act, mid+h/2+52, a)
        self.straight(act+w/2+12, mid, out-158, mid, INK, s+.4, t)
        label(d["output"], out, mid+h/2+52, ease(t, s+.7, .6))
        first, cycle = s+.8, 3.1
        if t > first:
            now = (t-first) % cycle
            pose = smooth(now/1.7)
            a = ease(now, 0, .25)*(1-ease(now, cycle-.25, .25))
            for q, alpha in ((0, .26), (.5, .46), (pose, 1)):
                if q < pose or alpha == 1:
                    trail = clamp((pose-q)*5) if alpha < 1 else 1
                    gripper(out-62+136*q, mid+34-82*q, 176, ((0, 0, a*alpha*trail),))

        # training, then deployment
        later = ease(t, switch, .8)
        for name, x, k in zip(d["phases"], (1330, 1600), (1-later, later)):
            self.rect(x, 1018, 250, 5, LINE)
            self.rect(x, 1018, 250, 5, faded(ORANGE, k))
            self.txt(name, x+125, 1002, 34, 2, 0xff8494A2, .5)
            self.txt(name, x+125, 1002, 34, 2, faded(INK, k), .5)

    def examples(self, d, t):
        self.chapter(d)
        n = len(self.media)
        w = (1740-24*(n-1))/n
        for i, (frame, name) in enumerate(zip(self.media, d["labels"])):
            x = 90+i*(w+24)
            a = ease(t, d["reveal"][i], .5) if "reveal" in d else 1
            self.picture(frame, x, 235, w, 624, cover=True, focus=.16 if n == 3 else .23, alpha=.22+.78*a)
            self.speed(d["videos"][i], x, 235)
            self.rect(x, 859, w*a, 6, ORANGE if name != "Rigid" else BLUE)
            self.txt(name, x+w/2, 932, 42, 2, INK, .5)
            if "outcomes" in d and t > d["seconds"]*.76:
                self.txt(d["outcomes"][i], x+w/2, 994, 37, 1, GREY, .5)

    def rates(self, d, t):
        self.c.clear(NIGHT)
        self.chapter(d, dark=True)
        blocks = [(top, [(top+54+56*i, name, name == "STIFF") for i, name in enumerate(d["labels"])]) for top in (516, 758)]
        for (top, rows), chart, start in zip(blocks, d["charts"], d["reveal"]):
            shown = .35+.65*ease(t, start, .5)
            self.rect(68, rows[-1][0]-27, 1784, 54, 0xff1A3245)
            self.txt(chart, 92, top, 30, 2, faded(WARM, shown))
            for y, name, stiff in rows:
                self.txt(name, 92, y+11, 31, 2 if stiff else 1, WHITE if stiff else PALE)
        for n, (name, photo, *values) in enumerate(d["objects"]):
            x, late = 262+257*n + (30 if photo is None else 0), t-.3-.35*n
            a = ease(late, 0, .6)
            if photo:  # the lower part of the photo shows the object
                self.picture(photo, x, 228, 234, 186, crop=(0, 98, 468, 322), cover=True, alpha=.2+.8*a)
            else:
                self.line(x-28, 228, x-28, 951, 0xff39536A)
                self.txt(f"{values[0][-1]}%", x-4, 338, 104, 2, faded(WARM, a))
                self.txt("success with STIFF", x, 388, 28, 2, faded(WHITE, a))
            self.txt(name, x, 457, 34, 2, faded(WHITE, .35+.65*a))
            for k, (_, rows) in enumerate(blocks):
                s = late if k == 0 else t-d["reveal"][1]-.07*n
                top = max(v for o in d["objects"] for v in o[2+k] if v is not None)
                for i, (y, _, stiff) in enumerate(rows):
                    value, start = values[k][i], .3+.1*i
                    if value is None:
                        self.txt("N/A", x, y+11, 30, 1, faded(PALE, ease(s, start, .5)))
                        continue
                    length = 126*value/top*ease(s, start, .9)
                    self.rect(x, y-18, length, 36, ORANGE if stiff else 0xff88A8BC)
                    if s >= start+.87:
                        self.txt(f"{value:.2f}" if k else f"{value}%", x+12+length, y+11, 30, 2, WHITE)
        self.txt(d["note"], 92, 1013, 30, 1, PALE)

    def close(self, d, t):
        self.picture("stiff_logo.png", 88, 105, 112, 112)
        self.txt("STIFF", 220, 193, 90, 2)
        self.txt(d["heading"], 87, 360, 72, 2, INK, limit=957)
        self.rect(93, 534, 696*ease(t, 0, .9), 5, ORANGE)
        self.txt(BOOK["url"], 92, 621, 48, 1, RUST)
        self.picture(d["image"], 1052, 34, 850, 785)
        self.txt(d["note"], 92, 831, 32, 1, GREY)
        self.logos()
        if "credit" in d:
            self.txt(d["credit"], W/2, 1058, 22, 0, GREY, .5)

    def draw(self, d, t, streams):
        self.c.clear(WHITE)
        self.media = [stream.frame() for stream in streams]
        style = {"banana":"examples", "trials":"examples"}
        getattr(self, style.get(d["id"], d["id"]))(d, t)


def narration(d, clips):
    """Spoken sentences of a scene as (start, end, text, file), in seconds of the scene.

    An item of "narration" is a text that follows the previous one, or [start, text]. The scene lasts
    until shortly after the last word, or longer if "seconds" asks for it. A word in place of a time
    in "reveal", "gap" or "switch" stands for the moment when it is spoken.
    """
    end, spoken, said = -.1, [], []
    for n, item in enumerate(d["narration"], 1):
        wanted, text = item if isinstance(item, list) else (0, item)
        name = f"{d['id']}_{n}"
        if clips.get(name, {}).get("text") != text:
            raise ValueError(f"The recording {name} does not match narration.json. Run narrate.py.")
        start = max(wanted, end+.4)
        end = start+clips[name]["seconds"]
        spoken.append((start, end, text, HERE / "voice" / (name + ".flac")))
        said += [(word.lower(), start+at) for word, at in clips[name]["words"]]
    d["seconds"] = max(d["seconds"], end+.45)
    for key in ("reveal", "gap", "switch"):
        if key in d:
            left, times = iter(said), []  # each word is searched after the previous one
            for item in d[key] if isinstance(d[key], list) else [d[key]]:
                at = next((s for word, s in left if word == item), None) if isinstance(item, str) else item
                if at is None:
                    raise ValueError(f"The word {item} is not spoken in {d['id']}")
                times.append(max(0, at-.15) if isinstance(item, str) else at)
            d[key] = times if isinstance(d[key], list) else times[0]
    return spoken


def soundtrack(shots, path):
    """Place the recorded sentences on a silent track with the length of the film."""
    track, offset = bytearray(2*sum(round(d["seconds"]*FPS) for d in shots)*RATE//FPS), 0
    for d in shots:
        for start, _, _, clip in d["spoken"]:
            args = [FF, "-v", "error", "-i", str(clip), "-ac", "1", "-ar", str(RATE),
                    "-f", "s16le", "pipe:1"]
            sound = subprocess.run(args, capture_output=True, check=True).stdout
            at = 2*(offset+round(start*RATE))
            track[at:at+len(sound)] = sound
        offset += round(d["seconds"]*FPS)*RATE//FPS
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes(track)


def timestamp(seconds):
    ms = round(seconds*1000)
    return f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02}.{ms%1000:03}"


def render(preview, selected, narrated):
    folder = ROOT / "tmp/film" if preview or selected else MEDIA
    folder.mkdir(parents=True, exist_ok=True)
    output = folder / ("stiff-presentation-narrated.mp4" if narrated else "stiff-presentation.mp4")
    if narrated:  # other timings and the sentences, in a file of their own
        changes = json.loads((HERE / "narration.json").read_text(encoding="utf8"))
        clips = json.loads((HERE / "voice/clips.json").read_text(encoding="utf8"))
        for d in BOOK["scenes"]:
            d.update({"seconds": 0, **changes[d["id"]]})
            d["spoken"] = narration(d, clips)
    shots = [d for d in BOOK["scenes"] if not selected or d["id"] in selected]
    if not shots:
        raise ValueError("Check scene IDs in storyboard.json")
    total = sum(round(d["seconds"]*FPS) for d in shots)
    frame, elapsed, cues = Frame(), 0, ["WEBVTT", ""]
    sound = folder / "narration.wav"
    if not preview:
        audio = ["-an"]
        if narrated:
            soundtrack(shots, sound)
            audio = ["-i", str(sound), "-f", "lavfi", "-i", ROOM, "-filter_complex",
                     "[1:a][2:a]amix=duration=first:normalize=0[a]", "-map", "0:v", "-map", "[a]",
                     "-c:a", "aac", "-b:a", "160k", "-ac", "2", "-metadata", "comment="+BOOK["scenes"][-1]["credit"]]
        args = [FF, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgra",
                "-s", f"{W}x{H}", "-r", str(FPS), "-i", "pipe:0", *audio,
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
            for begin, end, text, *_ in d.get("spoken", [(0, count/FPS-.2, d["caption"])]):
                cues.extend([f"{timestamp(elapsed/FPS+begin)} --> {timestamp(elapsed/FPS+end+.2)}", text, ""])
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
                        if d["id"] == "title" and i == 0 and not narrated:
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
            code = encoder.wait()
            if narrated:
                sound.unlink(missing_ok=True)
            if code:
                raise RuntimeError("FFmpeg failed")
    if not preview:
        output.with_suffix(".part.mp4").replace(output)
        output.with_suffix(".vtt").write_text("\n".join(cues), encoding="utf8")
    print("Duration", timestamp(total/FPS), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview", action="store_true", help="Render one PNG per scene")
    parser.add_argument("--only", nargs="+", help="Render a subset to tmp/film")
    parser.add_argument("--narrated", action="store_true", help="Render the version with sound (narration.json)")
    args = parser.parse_args()
    render(args.preview, args.only, args.narrated)
