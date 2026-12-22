"""Typeset the STIFF overview from the original CAD renders and rig data.

Run python tools/build_overview.py with ReportLab, NumPy and PyMuPDF on
Windows with Segoe UI. The three original illustrations (q1.png, m2.png
and object.png) come from twin/results/figure1/, the learning renders from
twin/results/learning_fig/.
Like the paper figures, the source datasets live outside Git, under twin/.
"""

import json
from io import BytesIO
from pathlib import Path

import numpy as np
import pymupdf
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from build_learning_diagram import Diagram

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "twin/results"
TEASER = ROOT / "static/images/stiff/teaser"
INK, SUB, RULE = "#152738", "#415366", "#d7e0e6"
ORANGE, BLUE, GRAY = "#e45b0d", "#12608d", "#889bad"
WHITE = "#ffffff"


def load_curves():
    """Average the loading part of each trial for the illustrated probe angle."""
    trials = []
    for f in sorted((ROOT / "twin/data/force_deformation").glob("*_50deg_*_T*.csv")):
        data = np.loadtxt(f, delimiter=",", usecols=(0, 1), skiprows=1)
        trials.append(data[:data[:, 0].argmax() + 1])
    assert len(trials) == 10
    measured = np.mean(trials, axis=0)
    scale = json.loads((RESULTS / "compare_rig_stick.json").read_text())["scale"]
    sim = np.loadtxt(RESULTS / "press_theta50_stick.csv", delimiter=",", skiprows=1)
    model = np.column_stack([np.r_[0, 1.47, sim[:, 0]], np.r_[0, 0, abs(sim[:, 7]) * scale]])
    summary = json.loads((RESULTS / "paper/summary.json").read_text())["angles"]["50"]
    assert np.isclose(measured[-1, 1], summary["F20_rig"])
    assert np.isclose(model[-1, 1], summary["F_end_fem"])
    return measured, model


class Overview:
    def __init__(self, width, height):
        self.pdf = BytesIO()
        # Lay out each column in a local 480-unit grid, measured from its top.
        scale = 7.1 * 72 / width
        self.page = Canvas(self.pdf, pagesize=(width * scale, height * scale), invariant=1)
        self.page.setTitle("STIFF | Grasping, Digital Twin, Sensorized YCB Objects and Learning")
        self.page.setAuthor("STIFF project")
        self.page.scale(scale, scale)
        self.page.translate(0, height)

    def text(self, x, y, value, size=23, font="regular", color=INK, align="left"):
        self.page.setFont(font, size)
        self.page.setFillColor(HexColor(color))
        draw = {"left": self.page.drawString, "center": self.page.drawCentredString,
                "right": self.page.drawRightString}
        draw[align](x, -y, value)

    def line(self, points, color=RULE, width=1.6, dash=None):
        p = self.page
        p.saveState()
        p.setStrokeColor(HexColor(color))
        p.setLineWidth(width)
        p.setLineJoin(1)
        p.setLineCap(1)
        if dash:
            p.setDash(dash)
        path = p.beginPath()
        path.moveTo(points[0][0], -points[0][1])
        for x, y in points[1:]:
            path.lineTo(x, -y)
        p.drawPath(path)
        p.restoreState()

    def dot(self, x, y, color):
        self.page.setFillColor(HexColor(color))
        self.page.setStrokeColor(HexColor(WHITE))
        self.page.setLineWidth(2)
        self.page.circle(x, -y, 4.9, fill=1)

    def leader(self, *points):
        self.line(points, WHITE, 4.8)
        self.line(points, SUB, 1.9)
        self.dot(*points[0], INK)

    def arrow(self, x, y, dx, dy, width=3):
        length = (dx**2 + dy**2)**0.5
        u, v = dx / length, dy / length
        tip = (x + dx, y + dy)
        self.line([(x, y), tip], ORANGE, width)
        wings = [(tip[0] - 7*u + s*v, tip[1] - 7*v - s*u) for s in (-6, 6)]
        self.line([wings[0], tip, wings[1]], ORANGE, width)

    def scene(self, name, title, center, top, width):
        image = RESULTS / "figure1" / (name + ".png")
        height = width * 1040 / 1280
        self.page.drawImage(str(image), center - width/2, -top-height, width, height)
        self.text(240, 38, title, 30, "bold", align="center")
        self.line([(17, 462), (463, 462)])

    def comparisons(self, title, labels, metrics):
        self.text(240, 501, title, 25, "semibold", SUB, "center")
        for i, label in enumerate(labels):
            self.text(17, 585 + i*39, label, 23, "bold" if label == "STIFF" else "regular")
        # Each metric has its own zero-based scale. Keep the measured ratios.
        for x, (metric, direction, values) in zip((120, 302), metrics):
            self.arrow(x + 7, 537 - direction*9, 0, direction*18)
            self.text(x + 23, 545, metric, 22, "semibold")
            for i, value in enumerate(values):
                self.page.setFillColor(HexColor(ORANGE if labels[i] == "STIFF" else GRAY))
                self.page.rect(x, -587 - i*39, 158*value/max(values), 19, fill=1, stroke=0)

    def grasp(self):
        self.scene("q1", "STIFF fingers on ALOHA", 234, 62, 488)
        self.leader((228, 360), (275, 406), (445, 406))
        self.text(446, 395, "TPU sections", 23, "semibold", align="right")
        self.text(446, 434, "bend to fit", 22, "regular", SUB, "right")
        # Gripping and holding study, high misalignment (40-50 degrees).
        self.comparisons("Grasping at large tilt angles", ["Classic", "Solid", "STIFF"], [
            ("Torque", 1, [606.18, 539.56, 492.99]),
            ("Holding force", -1, [15.47, 24.98, 26.55]),
        ])

    def twin(self, measured, model):
        self.scene("m2", "Digital Twin", 236, 62, 483)
        self.text(367, 365, "Displacement", 22, "semibold", align="center")
        colors = ["#27419c", "#008fcd", "#1dc3af", "#e6d83e", "#ff8014", "#d32822"]
        self.page.saveState()
        bar = self.page.beginPath()
        bar.rect(288, -393, 159, 13)
        self.page.clipPath(bar, stroke=0)
        self.page.linearGradient(288, 0, 447, 0, list(map(HexColor, colors)))
        self.page.restoreState()
        self.text(288, 421, "Low", 21, "regular", SUB)
        self.text(447, 421, "High", 21, "regular", SUB, "right")
        self.text(240, 501, "Probe force during loading", 25, "semibold", SUB, "center")
        # The plot is centered and as wide as its title, so the curve does not look stretched.
        left, right, top, base, newton = 88, 392, 521, 645, 23.5
        self.line([(left, top), (left, base), (right, base)], "#c4cfd9")
        self.line([(left, base - 2*newton), (right, base - 2*newton)], "#e1e7eb")
        self.line([(left + 164, base - 4*newton), (right, base - 4*newton)], "#e1e7eb")

        def project(data):
            return [(left + d*(right-left)/20.05, base - f*newton) for d, f in data]

        self.line(project(measured[::5]), BLUE, 4.5)
        self.line(project(model), ORANGE, 3.3, [7, 5])
        for x, y in project(model[2:]):
            self.dot(x, y, ORANGE)
        for y, label, color in [(533, "Measured", BLUE), (563, "Simulated", ORANGE)]:
            self.line([(left + 14, y), (left + 46, y)], color, 3.8)
            if color == ORANGE:
                self.dot(left + 30, y, color)
            self.text(left + 58, y+7, label, 21, "semibold")
        self.text(240, 677, "Probe travel", 22, "regular", SUB, "center")

    def objects(self):
        self.scene("object", "Sensorized YCB Objects", 239, 65, 474)
        self.leader((244, 237), (219, 116), (21, 116))
        self.text(21, 104, "Force/torque", 23, "semibold")
        self.text(21, 145, "sensor", 22, "regular", SUB)
        self.leader((302, 233), (345, 366), (459, 366))
        self.text(459, 395, "Swappable", 23, "semibold", align="right")
        self.text(459, 422, "adapter", 23, "semibold", align="right")
        # Participant means across the four objects shared by all designs.
        self.comparisons("Teleoperated pick-and-place", ["Rigid", "Classic", "STIFF"], [
            ("Peak force", 1, [15.97, 11.93, 9.96]),
            ("Task time", 1, [19.68, 12.99, 12.32]),
        ])

    def learning(self, compact):
        """Short form of the ACT diagram (build_learning_diagram.py) with the same renders."""
        art = Diagram(self.page)

        def label(x, y, title, detail=None):
            self.text(x, y, title, 23, "semibold", align="center")
            if detail:
                self.text(x, y+27, detail, 21, "regular", SUB, "center")

        def scaled(draw, x, y, factor):
            self.page.saveState()
            self.page.translate(x, -y)
            self.page.scale(factor, factor)
            draw(0, 0)
            self.page.restoreState()

        def inputs(xs, y, base):
            scaled(art.photos, xs[0], y, .70)
            art.render("arm", xs[1], y, 122)
            art.render("object", xs[2], y, 126)
            label(xs[0], base, "Images")
            label(xs[1], base, "Joint states")
            label(xs[2], base, "Force", "training only")

        if compact:
            self.text(240, 38, "Learning", 30, "bold", align="center")
            inputs((88, 240, 398), 122, 208)
            art.flow((88, 222, 88, 262, 200, 236, 200, 272), color=BLUE, width=4.5, size=.78)
            art.flow((240, 222, 240, 240, 240, 254, 240, 264), color=BLUE, width=4.5, size=.78)
            art.flow((398, 250, 398, 274, 280, 246, 280, 272), color=ORANGE, width=4.5, dash=[.1, 9], size=.78)
            art.render("encoder", 240, 372, 146)
            self.text(330, 382, "ACT policy", 23, "semibold")
            art.flow((190, 446, 190, 478, 112, 462, 112, 494), color=BLUE, width=4.5, size=.78)
            art.flow((290, 446, 290, 478, 368, 462, 368, 494), color=ORANGE, width=4.5, size=.78)
            scaled(lambda x, y: art.action(x, y, arrow=False), 114, 571, .86)
            scaled(art.force, 368, 582, .86)
            label(112, 677, "Predicted action")
            label(368, 677, "Predicted force")
        else:
            self.line([(17, 0), (1423, 0)])
            self.text(17, 100, "Learning", 30, "bold")
            inputs((258, 432, 606), 86, 172)
            for start in (706, 906):
                self.arrow(start, 90, 36, 0, 4)
            art.render("encoder", 826, 86, 114)
            label(826, 172, "ACT policy")
            scaled(art.action, 1060, 76, .77)
            scaled(art.force, 1318, 86, .82)
            label(1056, 172, "Predicted action")
            label(1318, 172, "Predicted force")

    def render(self, columns, curves, filename, pixels):
        drawings = (self.grasp, lambda: self.twin(*curves), self.objects,
                    lambda: self.learning(compact=columns < 3))
        for i, draw in enumerate(drawings):
            self.page.saveState()
            self.page.translate(480*(i % columns), -710*(i // columns))
            draw()
            self.page.restoreState()
        self.page.save()
        if columns == 3:
            (ROOT / "output/pdf/STIFF_Figure_1.pdf").write_bytes(self.pdf.getvalue())
        with pymupdf.open(stream=self.pdf.getvalue(), filetype="pdf") as doc:
            page = doc[0]
            assert not any(c.isdigit() for c in page.get_text())
            zoom = pixels / page.rect.width
            pixmap = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom))
            pixmap.save(TEASER / filename, jpg_quality=94)
            print(filename, pixmap.width, pixmap.height)


if __name__ == "__main__":
    for name, font in [("regular", "segoeui"), ("semibold", "seguisb"), ("bold", "segoeuib")]:
        pdfmetrics.registerFont(TTFont(name, f"C:/Windows/Fonts/{font}.ttf"))
    curves = load_curves()
    Overview(1440, 926).render(3, curves, "figure1.png", 2880)
    Overview(960, 1400).render(2, curves, "figure1-tablet.jpg", 1920)
    Overview(480, 2820).render(1, curves, "figure1-mobile.jpg", 864)
