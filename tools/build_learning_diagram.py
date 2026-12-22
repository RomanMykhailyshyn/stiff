"""Draw the ACT learning diagram in the style of the overview figure.

usage: twin/.venv/Scripts/python tools/build_learning_diagram.py [paper.pdf]
Writes static/images/stiff/learning/act_force.svg and, if a path is given, a vector PDF for the paper
(one column wide). Needs ReportLab and PyMuPDF on Windows with Segoe UI. The CAD renders come from
twin/results/learning_fig/ (scenes.py, Render.cs); like the other figure sources they live outside Git.
"""

import sys
from io import BytesIO
from math import atan2, degrees
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw, ImageFilter
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "twin/results/learning_fig"
PHOTOS = ROOT / "tools/presentation/art"
INK, SUB, RULE, WHITE = "#152738", "#415366", "#c3d0d9", "#ffffff"
ORANGE, BLUE = "#e45b0d", "#12608d"
W, H = 1000, 640                     # drawing units; 1000 units = 3.5 in, one paper column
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
        self.p = Canvas(self.file, pagesize=(W*k, H*k), invariant=1)
        self.p.setTitle("ACT with auxiliary force prediction")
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
        im = Image.open(ART / (name + ".png")).convert("RGBA")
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

    def link(self, x, y, u, v, color, dash=None):
        """Horizontal at both ends; (u, v) is the tip of the arrow."""
        u -= 20
        m = (x+u)/2
        self.flow((x, y, m, y, m, v, u-6, v), (u-6, v, u-4, v, u-2, v, u, v), color=color, dash=dash)

    def photos(self, x, y):
        """Camera frames as a fanned stack."""
        frames = ("orange", "pear", "banana")
        w, h, step, pad = 172, 128, 17, 14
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
            im = Image.open(PHOTOS / f"policy_{name}.jpg").convert("RGB")
            im = im.crop((0, 60, im.width, 60+round(im.width*(h-8)/(w-8)))).resize(((w-8)*k, (h-8)*k), Image.LANCZOS)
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

    def force(self, x, y):
        """Schematic contact force over time, no values."""
        w, h = 176, 118
        left, base = x-w/2, self.h-y-h/2
        p = self.p
        points = [(0, .03), (.12, .03, .16, .04, .22, .10), (.32, .22, .30, .86, .46, .88),
                  (.60, .90, .64, .72, .72, .70), (.84, .67, .80, .04, 1, .03)]

        def trace(path):
            path.moveTo(left+w*points[0][0], base+h*points[0][1])
            for c in points[1:]:
                path.curveTo(*[left+w*v if i % 2 == 0 else base+h*v for i, v in enumerate(c)])
        p.saveState()
        area = p.beginPath()
        trace(area)
        area.lineTo(left+w, base)
        area.lineTo(left, base)
        area.close()
        p.clipPath(area, stroke=0)
        p.linearGradient(0, base+h, 0, base, (HexColor("#f7a877"), HexColor("#fef3ec")))
        p.restoreState()
        p.setStrokeColor(HexColor("#8fa2b1"))
        p.setLineWidth(4)
        p.setLineCap(1)
        p.setLineJoin(1)
        axes = p.beginPath()
        axes.moveTo(left, base+h+14)
        axes.lineTo(left, base)
        axes.lineTo(left+w+6, base)
        p.drawPath(axes)
        p.setStrokeColor(HexColor(ORANGE))
        p.setLineWidth(8)
        line = p.beginPath()
        trace(line)
        p.drawPath(line)

    def draw(self):
        top, low = 146, 446           # centre lines of the action and force paths
        self.photos(116, 84)
        self.text(116, 201, "Images")
        self.render("arm", 116, 305, 160)
        self.text(116, 408, "Joint states")
        self.render("object", 116, 508, 160)
        self.text(116, 604, "Force")
        self.text(116, 631, "training only", 25, "regular", SUB)

        self.link(228, 86, 300, 258, BLUE)
        self.link(228, 300, 300, 300, BLUE)
        self.link(228, 508, 300, 342, ORANGE, [.1, 12])
        self.render("encoder", 396, 296, 176)
        self.text(396, 446, "State-force")
        self.text(396, 482, "encoder")

        self.link(496, 278, 572, top, BLUE)
        self.link(496, 322, 572, low, ORANGE)
        self.render("decoder", 654, top, 146)
        self.text(654, top+112, "Action")
        self.text(654, top+148, "decoder")
        self.render("auxiliary", 654, low, 146)
        self.text(654, low+94, "Auxiliary")
        self.text(654, low+130, "objective")

        self.link(740, top, 784, top, BLUE)
        self.link(740, low, 784, low, ORANGE)
        self.action(896, top)
        self.text(896, top+112, "Predicted")
        self.text(896, top+148, "action")
        self.force(898, low-6)
        self.text(896, low+94, "Predicted")
        self.text(896, low+130, "force")
        self.p.save()
        return self.file.getvalue()


if __name__ == "__main__":
    for name, face in (("regular", "segoeui"), ("semibold", "seguisb")):
        pdfmetrics.registerFont(TTFont(name, f"C:/Windows/Fonts/{face}.ttf"))
    pdf = Diagram().draw()
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_bytes(pdf)
    svg = pymupdf.open(stream=pdf)[0].get_svg_image(matrix=pymupdf.Matrix(4, 4), text_as_path=True)
    (ROOT / "static/images/stiff/learning/act_force.svg").write_text(svg, encoding="utf-8", newline="\n")
