"""Draw the ACT learning diagram in the style of the overview figure.

usage: python tools/build_learning_diagram.py [paper.pdf]
Writes static/images/stiff/learning/act_force.svg and, if a path is given, a vector PDF for the paper
(one column wide). Needs ReportLab and PyMuPDF on Windows with Segoe UI.
"""

import sys
from io import BytesIO
from pathlib import Path

import pymupdf
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "static/images/stiff"
INK, SUB, RULE, WHITE = "#152738", "#415366", "#c9d5dd", "#ffffff"
ORANGE, BLUE = "#e45b0d", "#12608d"
W, H = 1000, 424                     # drawing units; 1000 units = 3.5 in, one paper column


class Diagram:
    def __init__(self):
        self.file = BytesIO()
        k = 252 / W
        self.p = Canvas(self.file, pagesize=(W*k, H*k), invariant=1)
        self.p.setTitle("ACT with auxiliary force prediction")
        self.p.scale(k, k)

    def text(self, x, y, value, size=30, font="semibold", color=INK, center=True):
        self.p.setFont(font, size)
        self.p.setFillColor(HexColor(color))
        (self.p.drawCentredString if center else self.p.drawString)(x, H-y, value)

    def box(self, x, y, w, h, fill=WHITE, stroke=RULE, r=16):
        self.p.setFillColor(HexColor(fill))
        self.p.setStrokeColor(HexColor(stroke))
        self.p.setLineWidth(3)
        self.p.roundRect(x, H-y-h, w, h, r, fill=1)

    def line(self, points, color, width=5, dash=None):
        self.p.setStrokeColor(HexColor(color))
        self.p.setLineWidth(width)
        self.p.setLineCap(1)
        self.p.setLineJoin(1)
        self.p.setDash(dash or [])
        path = self.p.beginPath()
        path.moveTo(points[0][0], H-points[0][1])
        for x, y in points[1:]:
            path.lineTo(x, H-y)
        self.p.drawPath(path)
        self.p.setDash([])

    def curve(self, start, *segments, color, width=5):
        self.p.setStrokeColor(HexColor(color))
        self.p.setLineWidth(width)
        self.p.setLineCap(1)
        path = self.p.beginPath()
        path.moveTo(start[0], H-start[1])
        for a, b, c, d, e, f in segments:
            path.curveTo(a, H-b, c, H-d, e, H-f)
        self.p.drawPath(path)

    def dot(self, x, y, r, fill, stroke=None):
        self.p.setFillColor(HexColor(fill))
        self.p.setStrokeColor(HexColor(stroke or fill))
        self.p.setLineWidth(4)
        self.p.circle(x, H-y, r, fill=1)

    def arrow(self, x, u, y, color, dash=None):
        self.line([(x+6, y), (u-16, y)], color, 5, dash)
        path = self.p.beginPath()
        path.moveTo(u-3, H-y)
        path.lineTo(u-22, H-y+11)
        path.lineTo(u-22, H-y-11)
        path.close()
        self.p.setFillColor(HexColor(color))
        self.p.drawPath(path, stroke=0, fill=1)

    def photo(self, name, crop, x, y, w, h):
        im = Image.open(SITE / name).convert("RGB").crop(crop).resize((4*w, 4*h), Image.LANCZOS)
        self.p.saveState()
        clip = self.p.beginPath()
        clip.roundRect(x, H-y-h, w, h, 9)
        self.p.clipPath(clip, stroke=0)
        self.p.drawImage(ImageReader(im), x, H-y-h, w, h)
        self.p.restoreState()

    def force_icon(self, x, y):
        self.line([(x, y-31), (x, y+27), (x+68, y+27)], "#9fb0bd", 4)
        self.curve((x+6, y+20), (x+24, y+20, x+20, y-24, x+36, y-24), (x+50, y-24, x+46, y+14, x+64, y+14),
                   color=ORANGE, width=6)

    def draw(self):
        # inputs
        for y in (12, 158, 304):
            self.box(2, y, 240, 108)
        self.photo("learning-banana.jpg", CROP, 14, 24, 84, 84)
        self.text(170, 76, "Images")
        joints = [(28, 243), (42, 202), (75, 188), (90, 213)]
        self.line(joints, "#7f94a5", 9)
        self.line([(16, 246), (42, 246)], INK, 8)
        for x, y in joints[:3]:
            self.dot(x, y, 7, WHITE, BLUE)
        self.line([(83, 226), (90, 213), (101, 222)], INK, 5)
        self.text(170, 204, "Joint")
        self.text(170, 239, "states")
        self.force_icon(24, 358)
        self.text(170, 353, "Force")
        self.text(170, 385, "training only", 21.5, "regular", SUB)
        self.arrow(242, 304, 66, BLUE)
        self.arrow(242, 304, 212, BLUE)
        self.arrow(242, 304, 358, ORANGE, [2, 11])

        # network
        self.box(304, 12, 200, 400, INK, INK)
        self.text(404, 204, "State-force", 33, color=WHITE)
        self.text(404, 243, "encoder", 33, color=WHITE)
        self.arrow(504, 562, 112, BLUE)
        self.arrow(504, 562, 312, ORANGE)
        self.box(562, 48, 178, 128, BLUE, BLUE)
        self.text(651, 104, "Action", 33, color=WHITE)
        self.text(651, 143, "decoder", 33, color=WHITE)
        self.box(562, 248, 178, 128, "#fdefe6", ORANGE)
        self.text(651, 304, "Auxiliary", 33)
        self.text(651, 343, "objective", 33)

        # outputs
        self.arrow(740, 796, 112, BLUE)
        self.arrow(740, 796, 312, ORANGE)
        for y, name in ((112, "action"), (312, "force")):
            self.box(796, y-54, 202, 108)
            self.text(928, y-6, "Predicted", 26)
            self.text(928, y+27, name, 26)
        for x, y in ((811, 140), (821, 117), (837, 101)):
            self.dot(x, y, 5, BLUE)
        self.line([(837, 101), (851, 88)], BLUE, 5)
        self.line([(839, 87), (852, 87), (852, 100)], BLUE, 5)
        self.p.saveState()
        self.p.translate(810, 0)
        self.p.scale(.76, 1)
        self.force_icon(0, 312)
        self.p.restoreState()
        self.p.save()
        return self.file.getvalue()


CROP = (120, 30, 620, 530)            # gripper, banana and basket in the camera frame

if __name__ == "__main__":
    for name, face in (("regular", "segoeui"), ("semibold", "seguisb")):
        pdfmetrics.registerFont(TTFont(name, f"C:/Windows/Fonts/{face}.ttf"))
    pdf = Diagram().draw()
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_bytes(pdf)
    svg = pymupdf.open(stream=pdf)[0].get_svg_image(matrix=pymupdf.Matrix(4, 4), text_as_path=True)
    (SITE / "learning/act_force.svg").write_text(svg, encoding="utf-8", newline="\n")
