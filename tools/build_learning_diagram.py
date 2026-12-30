"""Draw the ForceACT learning diagram in the style of the overview figure.

usage: twin/.venv/Scripts/python -B tools/build_learning_diagram.py [paper.pdf]
Writes static/images/stiff/learning/act_force.svg and, if a path is given, a vector PDF for the paper
(one column wide). Needs ReportLab, PyMuPDF and Matplotlib on Windows with Segoe UI. The CAD renders and
the camera pictures come from twin/results/learning_fig/ (new/build_new.sh); like the other figure
sources they live outside Git.
"""

import sys
from io import BytesIO
from math import atan2, degrees
from pathlib import Path

import pymupdf
from matplotlib.font_manager import FontProperties
from matplotlib.textpath import TextPath
from PIL import Image, ImageDraw, ImageFilter
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "twin/results/learning_fig"
NEW = ART / "new"
INK, SUB, WHITE = "#152738", "#415366", "#ffffff"
ORANGE, BLUE = "#e45b0d", "#12608d"
W, H, HEAD = 1000, 676, 58                     # drawing units; 1000 units = 3.5 in, one paper column
FONTS = (("semibold", "seguisb"), ("bold", "segoeuib"), ("italic", "seguisbi"))
SHARP = 2.4                          # image pixels per drawing unit


class Diagram:
    def __init__(self, page=None):
        """Start a new page, or draw on an existing one whose y axis starts at the top (build_overview.py)."""
        self.h = 0 if page else H
        if page:
            self.p = page
            return
        self.file = BytesIO()
        k = 252 / W
        self.p = Canvas(self.file, pagesize=(W*k, (H+HEAD)*k), invariant=1, initialFontName="semibold")
        self.p.setTitle("ForceACT: Action Chunking Transformer with force input")
        self.p.scale(k, k)

    def text(self, x, y, value, size=31, font="semibold", color=INK):
        self.p.setFont(font, size)
        self.p.setFillColor(HexColor(color))
        self.p.drawCentredString(x, self.h-y, value)

    def image(self, im, x, y, w, alpha=1.):
        """Place an RGBA image centred on (x, y) with width w."""
        h = w*im.height/im.width
        im = im.resize((round(w*SHARP), round(h*SHARP)), Image.LANCZOS)
        if alpha < 1:
            im.putalpha(im.getchannel("A").point(lambda v: round(v*alpha)))
        self.p.drawImage(ImageReader(im), x-w/2, self.h-y-h/2, w, h, mask="auto")

    def render(self, name, x, y, w, alpha=1.):
        path = NEW / (name + ".png")
        im = Image.open(path if path.exists() else ART / (name + ".png")).convert("RGBA")
        self.image(im.crop(im.getchannel("A").point(lambda v: 255*(v > 2)).getbbox()), x, y, w, alpha)

    def flow(self, *segments, color, width=6, dash=None, size=1):
        """Cubic segments (x0, y0, ..., x3, y3), then an arrow head along the last tangent."""
        self.p.setStrokeColor(HexColor(color))
        self.p.setFillColor(HexColor(color))
        self.p.setLineWidth(width)
        self.p.setLineCap(1)
        self.p.setLineJoin(1)
        self.p.setDash(dash or [])
        path = self.p.beginPath()
        path.moveTo(segments[0][0], self.h-segments[0][1])
        for _, _, a, b, c, d, x, y in segments:
            path.curveTo(a, self.h-b, c, self.h-d, x, self.h-y)
        self.p.drawPath(path)
        self.p.setDash([])
        self.p.saveState()
        self.p.translate(x, self.h-y)
        self.p.rotate(degrees(atan2(d-y, x-c)))
        self.p.setLineWidth(3)
        head = self.p.beginPath()
        head.moveTo(18*size, 0)
        head.lineTo(-2*size, 10*size)
        head.lineTo(-2*size, -10*size)
        head.close()
        self.p.drawPath(head, fill=1)
        self.p.restoreState()

    def photos(self, x, y):
        """The three camera views as a fanned stack."""
        frames = ("cam3", "cam1", "cam2")
        w, h, step, pad = 172, 129, 17, 14
        k = 3
        size = ((w+2*step+2*pad)*k, (h+2*step+2*pad)*k)
        out = Image.new("RGBA", size, (21, 39, 56, 0))
        for i, name in enumerate(frames):
            left, top = (pad+(2-i)*step)*k, (pad+i*step)*k
            mask = Image.new("L", size, 0)
            ImageDraw.Draw(mask).rounded_rectangle((left, top, left+w*k, top+h*k), 12*k, fill=255)
            shadow = Image.new("RGBA", size, (21, 39, 56, 0))
            shadow.putalpha(mask.filter(ImageFilter.GaussianBlur(5*k)).point(lambda v: v*.4))
            out = Image.alpha_composite(out, shadow)
            out.paste((255, 255, 255, 255), (0, 0), mask)
            im = Image.open(NEW / f"{name}.jpg").convert("RGB")
            im = im.resize(((w-8)*k, (h-8)*k), Image.LANCZOS)
            inner = Image.new("L", im.size, 0)
            ImageDraw.Draw(inner).rounded_rectangle((0, 0, im.width-1, im.height-1), 9*k, fill=255)
            out.paste(im, (left+4*k, top+4*k), inner)
        self.image(out, x, y, size[0]/k)

    def action(self, x, y, arrow=True):
        """A chunk of future gripper poses."""
        for dx, dy, a in ((-46, 46, .28), (-6, 19, .5), (38, -10, 1)):
            im = Image.open(ART / "gripper.png").convert("RGBA")
            solid = im.getchannel("A").point(lambda v: 255*(v > 128))
            halo = Image.new("RGBA", im.size, WHITE)     # white rim, so the poses stay apart
            halo.putalpha(solid.filter(ImageFilter.MaxFilter(25)).filter(ImageFilter.GaussianBlur(3)))
            box = halo.getchannel("A").getbbox()
            im.putalpha(solid.filter(ImageFilter.GaussianBlur(.8)).point(lambda v: round(v*a)))
            self.image(Image.alpha_composite(halo, im).crop(box), x+dx, y+dy, 122)
        if arrow:
            self.flow((x-98, y-6, x-88, y-42, x-62, y-64, x-26, y-74), color=BLUE, width=5)

    def panel(self, x0, y0, x1, y1, tint, edge):
        p = self.p
        p.saveState()
        p.setFillColor(HexColor(tint))
        p.setStrokeColor(HexColor(edge))
        p.setLineWidth(2.6)
        p.setLineCap(1)
        p.setDash([9, 9])
        p.roundRect(x0, self.h-y1, x1-x0, y1-y0, 24, fill=1)
        p.restoreState()

    def mixed(self, x, y, parts, size=28, color=INK):
        """Centred line of (font, text) parts."""
        x -= sum(pdfmetrics.stringWidth(t, f, size) for f, t in parts)/2
        self.p.setFillColor(HexColor(color))
        for f, t in parts:
            self.p.setFont(f, size)
            self.p.drawString(x, self.h-y, t)
            x += pdfmetrics.stringWidth(t, f, size)

    def formula(self, x, y, tex, size, color=INK):
        """LaTeX formula as outlines, in the font of the paper's equations."""
        path = TextPath((0, 0), tex, size=size, prop=FontProperties(math_fontfamily="cm"), usetex=False)
        box = path.get_extents()
        out = self.p.beginPath()
        X = lambda v: v[0] + x - (box.x0+box.x1)/2
        Y = lambda v: v[1] + self.h - y
        last = None
        for v, code in path.iter_segments():
            v = v.reshape(-1, 2)
            if code == 1:
                out.moveTo(X(v[0]), Y(v[0]))
            elif code == 2:
                out.lineTo(X(v[0]), Y(v[0]))
            elif code == 3:                        # quadratic to cubic
                a, b = last + (v[0]-last)*2/3, v[1] + (v[0]-v[1])*2/3
                out.curveTo(X(a), Y(a), X(b), Y(b), X(v[1]), Y(v[1]))
            elif code == 4:
                out.curveTo(X(v[0]), Y(v[0]), X(v[1]), Y(v[1]), X(v[2]), Y(v[2]))
            elif code == 79:
                out.close()
                continue
            last = v[-1]
        self.p.setFillColor(HexColor(color))
        self.p.drawPath(out, stroke=0, fill=1, fillMode=1)

    def camera(self, name, x, y, w=164):
        """Camera picture in a white frame with a soft shadow."""
        k, pad = 3, 14
        h = w*3/4
        size = (round((w+2*pad)*k), round((h+2*pad)*k))
        box = (pad*k, pad*k, (pad+w)*k, (pad+h)*k)
        mask = Image.new("L", size, 0)
        ImageDraw.Draw(mask).rounded_rectangle(box, 12*k, fill=255)
        out = Image.new("RGBA", size, (21, 39, 56, 0))
        out.putalpha(mask.filter(ImageFilter.GaussianBlur(4.5*k)).point(lambda v: v*.42))
        out.paste((255, 255, 255, 255), (0, 0), mask)
        im = Image.open(NEW / f"{name}.jpg").convert("RGB").resize((round((w-8)*k), round((h-8)*k)), Image.LANCZOS)
        inner = Image.new("L", im.size, 0)
        ImageDraw.Draw(inner).rounded_rectangle((0, 0, im.width-1, im.height-1), 9*k, fill=255)
        out.paste(im, ((pad+4)*k, (pad+4)*k), inner)
        self.image(out, x, y, size[0]/k)

    def chunk(self, x, y, scale, arrow):
        self.p.saveState()
        self.p.translate(x, self.h-y)
        self.p.scale(scale, scale)
        self.h, h = 0, self.h
        self.action(0, 0, arrow=arrow)
        self.h = h
        self.p.restoreState()

    def straight(self, x, y, u, v, color, width=6, size=1.):
        """Straight arrow; (u, v) is the tip."""
        n = ((u-x)**2+(v-y)**2)**.5
        a, b = u-(u-x)/n*18*size, v-(v-y)/n*18*size
        self.flow((x, y, x+(a-x)/3, y+(b-y)/3, x+(a-x)*2/3, y+(b-y)*2/3, a, b), color=color, width=width, size=size)

    def draw(self):
        """The whole diagram: training on the left, inference on the right."""
        mid = 306                                   # main path
        self.mixed(W/2, 34-HEAD, [("bold", "ForceACT: "), ("semibold", "Action Chunking Transformer with force input")], 31)
        self.panel(5, 5, 352, H-5, "#fef5ef", "#f0a67c")
        self.panel(368, 5, W-5, H-5, "#f1f7fb", "#8fb9d2")

        # training only
        x, e = 86, 274
        self.chunk(x+4, 90, .68, False)
        self.text(x, 180, "Actions", 28)
        self.render("arm", x, 285, 134)
        self.text(x, 374, "Joint states", 28)
        self.render("object", x, 478, 136)
        self.text(x, 566, "Forces", 28)
        self.render("z_encoder", e, mid, 140)
        self.mixed(e, mid+106, [("italic", "z"), ("semibold", "-style")])
        self.text(e, mid+139, "encoder", 28)
        self.flow((160, 98, 205, 100, 240, 140, 243, 212), color=ORANGE)
        self.straight(160, mid, 202, mid, ORANGE)
        self.flow((162, 478, 192, 472, 208, 430, 213, 372), color=ORANGE)
        self.text(178, H-38, "Training only", 32, "bold", "#c04a06")

        # inference
        o, d, off, w = 605, 875, 82, 150
        for name, label, u, y in (("cam1", "Top view", o-off, 108), ("cam2", "Side view", o+off, 108), ("cam3", "Wrist view", o-off, 552)):
            self.camera(name, u, y, w)
            self.text(u, 36 if y < mid else H-34, label, 28)
        self.render("arm", o+off+2, 552, 128)
        self.text(o+off, H-34, "Joint states", 28)
        self.render("observation_encoder", o, mid, 172)
        self.text(o, mid+134, "Observation", 28)
        self.text(o, mid+167, "encoder", 28)
        self.straight(o-46, 172, o-46, 212, BLUE)
        self.straight(o+64, 172, o+64, 221, BLUE)
        self.flow((o-104, 486, o-104, 440, o-96, 410, o-70, 384), color=BLUE)
        self.flow((o+104, 486, o+104, 440, o+96, 410, o+70, 384), color=BLUE)
        self.render("decoder", d, mid, 146)
        self.text(d, mid+110, "Action", 28)
        self.text(d, mid+143, "decoder", 28)
        self.straight(348, mid, o-92, mid, INK, 8, 1.15)
        self.straight(o+96, mid, d-79, mid, INK, 8, 1.15)
        self.render("normal_z", 442, mid-52, 118)
        self.formula(442, mid+44, r"$z \sim \mathcal{N}(0, I)$", 27)
        self.chunk(d+3, 117, .74, True)
        self.text(d, 36, "Predicted actions", 28)
        self.straight(d, mid-82, d, mid-118, INK, 8, 1.)
        self.text(d, H-38, "Inference", 32, "bold", BLUE)
        self.p.save()
        return self.file.getvalue()


if __name__ == "__main__":
    for name, face in FONTS:
        pdfmetrics.registerFont(TTFont(name, f"C:/Windows/Fonts/{face}.ttf"))
    pdf = Diagram().draw()
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_bytes(pdf)
    svg = pymupdf.open(stream=pdf)[0].get_svg_image(matrix=pymupdf.Matrix(4, 4), text_as_path=True)
    (ROOT / "static/images/stiff/learning/act_force.svg").write_text(svg, encoding="utf-8", newline="\n")
