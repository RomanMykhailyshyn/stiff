"""Rebuild the STIFF hardware guide, object archive and rail diagram with Python and ReportLab.

Run after assembling the CAD archive. The guide is copied into both ZIPs
so the build instructions are available offline alongside the meshes.
"""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

import reportlab
from reportlab.graphics import renderPDF, renderSVG
from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).resolve().parents[1]
IMAGES = ROOT / "static/images/stiff"
GUIDE = ROOT / "output/pdf/STIFF_Hardware_Guide.pdf"
ZIP = ROOT / "static/cad/STIFF_CAD.zip"
OBJECT_ZIP = ROOT / "static/cad/STIFF_Objects.zip"
OBJECT_FILES = [
    ("Sensor adapter", "sens_cup_1.STL", "sens_cup_2.STL"),
    ("Banana", "banana1_mag.STL", "banana2_mag.STL"),
    ("Box", "box1_mag.STL", "box2_mag.STL"),
    ("Can", "Redbull_can1_mag.STL", "Redbull_can2_mag.STL"),
    ("Orange", "orange1_mag.STL", "orange2_mag.STL"),
    ("Pear", "pear1_mag.STL", "pear2_mag.STL"),
]
WEB = "https://romanmykhailyshyn.github.io/stiff/"
PAGE = WEB + "hardware.html"
FONT_DIR = Path(reportlab.__file__).parent / "fonts"
for name, file in (("Vera", "Vera.ttf"), ("Bold", "VeraBd.ttf")):
    pdfmetrics.registerFont(TTFont(name, str(FONT_DIR / file)))

W, H = A4
L, R = 38, W - 38
INK, SUB, RED, ORANGE, RULE, PALE, TINT = map(
    HexColor, ("#202933", "#455363", "#A33D08", "#F06E28", "#D6DBE0", "#F2F5F7", "#FFF2E8")
)


def rail_diagram():
    """Side view of the two M3 rail joints. Dimensions are schematic."""
    d = Drawing(320, 200)
    d.add(Rect(0, 0, 320, 200, fillColor=PALE, strokeColor=None))
    d.add(Rect(29, 91, 262, 21, fillColor=HexColor("#A4B2C2"), strokeColor=SUB))
    for x in (45, 275):
        d.add(Rect(x-23, 24, 46, 49, fillColor=HexColor("#DDE4EC"), strokeColor=SUB))
        d.add(Rect(x-9, 50, 18, 23, fillColor=HexColor("#F7BB69"), strokeColor=RED))
        for y in (54, 59, 64, 69):
            d.add(Line(x-7, y, x+7, y+2, strokeColor=RED))
        d.add(Rect(x-5, 91, 10, 21, fillColor=PALE, strokeColor=None))
        d.add(Rect(x-10, 103, 20, 9, fillColor=PALE, strokeColor=None))
        d.add(Rect(x-4, 143, 8, 26, fillColor=SUB, strokeColor=None))
        d.add(Rect(x-9, 169, 18, 11, fillColor=INK, strokeColor=None))
        d.add(Line(x, 89, x, 75, strokeColor=SUB, strokeDashArray=[2, 2]))
        d.add(Line(x, 139, x, 122, strokeColor=ORANGE, strokeWidth=3))
        d.add(Polygon([x-6, 125, x+6, 125, x, 114], strokeColor=None, fillColor=ORANGE))
    for y, label in [(162, "M3 bolts"), (97, "Steel rail"),
                     (56, "M3 heat-set inserts"), (30, "PLA end blocks")]:
        d.add(String(160, y, label, fontName="Helvetica-Bold", fontSize=14,
                     textAnchor="middle", fillColor=INK))
    return d


def text(x, top, value, size=10, bold=False, color=INK, right=False, url=None):
    font = "Bold" if bold else "Vera"
    width = pdfmetrics.stringWidth(value, font, size)
    if right:
        x -= width
    assert x + width <= R + 1, value
    pdf.setFont(font, size)
    pdf.setFillColor(color)
    pdf.drawString(x, H-top-size, value)
    if url:
        pdf.linkURL(url, (x, H-top-size-3, x+width, H-top+1), relative=0)


def paragraph(x, top, width, content, size=10, lead=14, color=SUB):
    for line in simpleSplit(content, "Vera", size, width):
        text(x, top, line, size, color=color)
        top += lead
    return top


def fill(x, y, w, h, color):
    pdf.setFillColor(color)
    pdf.rect(x, H-y-h, w, h, stroke=0, fill=1)


def photo(path, x, y, w):
    pdf.drawImage(str(IMAGES / path), x, H-y-w*0.625, w, w*0.625,
                  preserveAspectRatio=True, mask="auto")


def header(num, tag, bookmark):
    pdf.bookmarkPage(str(num))
    pdf.addOutlineEntry(bookmark, str(num))
    pdf.drawImage(str(IMAGES.parent / "stiff_logo.png"), L, H-48, 24, 24, mask="auto")
    text(L+31, 28, "STIFF", 12, True)
    text(L+79, 30, "HARDWARE GUIDE", 9, True, SUB)
    text(R, 30, tag.upper(), 9, True, RED, right=True)
    fill(L, 56, R-L, 1, RULE)
    fill(L, 56, 55, 2, ORANGE)
    fill(L, 797, R-L, 1, RULE)
    text(L, 806, "romanmykhailyshyn.github.io/stiff/hardware.html", 8.5, color=SUB, url=PAGE)
    text(R, 806, f"{num}  /  5", 9, True, right=True)


def note(y, title, body):
    fill(L, y, R-L, 64, TINT)
    fill(L, y, 3, 64, ORANGE)
    text(L+13, y+8, title, 10, True, RED)
    end = paragraph(L+13, y+24, R-L-26, body, 9.5, 13)
    assert end <= y + 62, title


def overview():
    header(1, "Parts and hardware", "Parts and hardware")
    text(L, 76, "Build the STIFF", 26, True)
    text(L, 108, "finger pair", 26, True)
    paragraph(L, 155, 282, "Retrofit one ALOHA gripper with two six-section Fin-Ray fingers on a shared steel rail.", 11, 16)
    text(L, 200, "Gripper CAD (ZIP)", 10, True, RED, url=WEB+"static/cad/STIFF_CAD.zip")
    text(L+122, 200, "Object models (ZIP)", 10, True, RED, url=WEB+"static/cad/STIFF_Objects.zip")
    photo("assembly/step_9.jpg", R-234, 76, 234)
    text(L, 249, "Materials for one gripper", 16, True)
    supplies = [
        ("Rail and carriages", "One 9 × 150 mm MGN9 rail and two MGN9C carriages.", "https://www.amazon.com/dp/B08JTWT7FD"),
        ("Flexible sections", "Overture TPU 95A, printed at 100% infill.", "https://www.amazon.com/dp/B07VDP2S3P"),
        ("Rigid parts", "Bambu Lab PLA for all 22 rigid pieces.", None),
        ("Friction tape", "3M Gripping Material TB641, cut into 12 strips.", "https://www.3m.com/3M/en_US/p/d/b40069682/"),
        ("Threaded inserts", "M3 heat-set inserts, including one per rail end block.", None),
        ("Reused hardware", "Four M2.5 T-nuts from the ALOHA 1010 profile, for the back-wall holders.", None),
    ]
    for i, (name, detail, link) in enumerate(supplies):
        y = 279 + 26*i
        fill(L, y, R-L, .55, RULE)
        text(L, y+6, name, 9.5, True, RED if link else INK, url=link)
        text(L+135, y+6, detail, 9.5, color=SUB)
    fill(L, 435, R-L, .55, RULE)
    text(L, 459, "Bolt and nut checklist", 16, True)
    text(R, 465, "Both fingers and the shared rail", 9, color=SUB, right=True)
    fasteners = [
        ("Rail to end blocks", "2 × M3 × 10", "2 inserts", "1"),
        ("Adapters to carriages", "8 × M3 × 12", "Carriage threads", "3"),
        ("Drive links", "2 × M3 × 10", "2 M3 nuts", "3"),
        ("Finger mounts", "4 × M3 × 20", "Mount threads", "4"),
        ("Back-wall holders", "4 × M2.5 × 6", "4 M2.5 T-nuts", "7"),
        ("Lower fasteners", "4 × M2 × 10", "4 M2 nuts", "8"),
        ("Middle and upper fasteners", "8 × M2 × 8", "8 M2 nuts", "8"),
    ]
    for i, row in enumerate([("Joint", "Qty × size (mm)", "Mating hardware", "Step")] + fasteners):
        y = 490 + i*26
        if i == 0:
            fill(L, y, R-L, 26, PALE)
        else:
            fill(L, y+26, R-L, .55, RULE)
        for offset, value in zip((8, 188, 317, 474), row):
            text(L+offset, y+6, value, 9.5, i == 0)
    note(718, "Check the bolt lengths before ordering",
         "The STEP assembly omits the bolts. These lengths are estimates from the assembly model. Check the thread depth and clearance on your own gripper, especially at the drive links.")
    pdf.showPage()


def printing():
    header(2, "Printing", "Print and prepare 34 pieces")
    text(L, 73, "Print and prepare 34 pieces", 23, True)
    paragraph(L, 112, R-L, "Open the parts folder in the CAD archive. Import the STL files in millimeters at 100% scale. Use the matching STEP files if you need to edit a part.", 10.5, 15)
    rows = [
        ("finger-section", "Finger sections", ["finger-section"], 12),
        ("fastener-lower", "Lower fasteners", ["fastener-lower-a", "fastener-lower-b"], 2),
        ("fastener-upper", "Upper fasteners", ["fastener-upper-a", "fastener-upper-b"], 4),
        ("holders", "Back-wall holders", ["holder-a", "holder-b"], 2),
        ("finger-mount", "Finger mounts", ["finger-mount"], 2),
        ("carriage-adapter", "Carriage adapters", ["carriage-adapter"], 2),
        ("rail-end-block", "Rail end blocks", ["rail-end-block"], 2),
    ]
    assert sum(len(names)*qty for _, _, names, qty in rows) == 34
    fill(L, 157, R-L, 25, PALE)
    for pos, label in [(7, "Preview"), (103, "Part"), (238, "STL download"), (411, "Qty"), (460, "Material")]:
        text(L+pos, 163, label, 9, True)
    for i, (img, label, names, qty) in enumerate(rows):
        y = 182 + 63*i
        photo("cad/"+img+".png", L+4, y+5, 85)
        text(L+103, y+24, label, 9.5, True)
        for j, name in enumerate(names):
            path = "static/cad/parts/"+name+".stl"
            assert (ROOT / path).is_file()
            top = y + (16 if len(names) == 2 else 24) + 16*j
            text(L+238, top, name+".stl", 9.2, color=RED, url=WEB+path)
            text(L+418, top, str(qty), 9.5, True)
        text(L+460, y+24, "PLA" if i else "TPU 95A", 9.5)
        fill(L, y+63, R-L, .55, RULE)
    text(L, 642, "Prepare the contact surfaces", 14, True)
    paragraph(L, 666, R-L, "Print the 12 flexible sections in TPU 95A at 100% infill. Glue a strip of 3M TB641 to the front wall of each section. Trim the edges flush so the strips cannot rub against each other.", 10, 14)
    note(718, "Sort the connector pairs",
         "Match A with B for each fastener. Set aside one lower pair and two upper pairs per finger. The optional comparison fingers are separate from this build.")
    pdf.showPage()


def assembly_page(number, title, intro, steps, bottom, first=1, pitch=143, width=200):
    header(number, "Assembly", title)
    text(R, 81, "Interactive guide", 9, True, RED, right=True, url=PAGE+"#assembly")
    text(L, 73, title, 23, True)
    text(L, 112, intro, 10, color=SUB)
    for i, (name, instructions, hardware) in enumerate(steps):
        step = first + i
        top = 145 + i*pitch
        if step == 1:
            pdf.saveState()
            pdf.translate(L, H-top-125)
            pdf.scale(.625, .625)
            renderPDF.draw(rail_diagram(), pdf, 0, 0)
            pdf.restoreState()
        else:
            photo(f"assembly/step_{step}.jpg", L, top, width)
        x = L+width+17
        pdf.setFillColor(ORANGE)
        pdf.circle(x+10, H-top-12, 10, stroke=0, fill=1)
        text(x+6.4, top+5, str(step), 10.5, True, INK)
        text(x+27, top+3, name, 12.5, True)
        base = top + pitch - 35
        end = paragraph(x, top+29, R-x, instructions, 10, 14)
        assert end <= base-1, name
        text(x, base, hardware, 9, True, RED)
        if i < len(steps)-1:
            fill(L, top+pitch-9, R-L, .55, RULE)
    note(718, *bottom)
    pdf.showPage()


def dataset_objects():
    header(5, "Dataset objects", "Sensorized YCB objects")
    text(L, 73, "Sensorized YCB objects", 23, True)
    paragraph(L, 112, R-L, "The STIFF dataset uses five modified Yale-CMU-Berkeley (YCB) objects. "
              "Each holds a 6-DoF force/torque sensor between two halves using a replaceable adapter.", 10.5, 15)
    pdf.drawImage(str(IMAGES / "hri/objects.jpg"), L, H-322, R-L, 173, preserveAspectRatio=True)
    text(L, 340, "Choose an object and the adapter", 14, True)
    text(R, 344, "Download all 12 STLs (ZIP)", 9, True, RED, right=True, url=WEB+"static/cad/STIFF_Objects.zip")
    paragraph(L, 366, R-L, "Import both halves of your chosen object and both adapter pieces in millimeters at 100% scale.")
    fill(L, 391, R-L, 23, PALE)
    for x, label in [(8, "Model"), (138, "Part 1"), (333, "Part 2")]:
        text(L+x, 396, label, 9.5, True)
    for i, (name, first, second) in enumerate(OBJECT_FILES):
        y = 414 + 24*i
        text(L+8, y+5, name, 9.5, True)
        for offset, file in [(138, first), (333, second)]:
            text(L+offset, y+5, file, 9.5, color=RED, url=WEB+"static/cad/objects/"+file)
        fill(L, y+24, R-L, .55, RULE)
    photo("objects/adapter.png", L, 581, 170)
    text(L+186, 577, "Fitting another sensor", 14, True)
    y = paragraph(L+186, 602, R-L-186,
                  "Keep the object halves. Both adapter pieces are 32 mm in diameter. Part 1 is 5 mm high and part 2 is 6 mm high. "
                  "Preserve the surfaces that seat in the object and change the sensor mount to match your hardware.", 9.5, 13)
    end = paragraph(L+186, y+7, R-L-186,
                    "Check the combined depth of the sensor and adapter. Route the cable through the channel and check that the halves do not pinch it.", 9.5, 13)
    assert end < 718
    note(718, "Recording the load during a grasp",
         "In the teleoperation study, we recorded three force components and three moments at 100 Hz. "
         "We used a one-second zeroing interval before each trial to measure the sensor offsets.")
    pdf.showPage()


def build():
    global pdf
    GUIDE.parent.mkdir(exist_ok=True, parents=True)
    pdf = Canvas(str(GUIDE), pagesize=A4, pageCompression=1)
    pdf.setCreator("STIFF hardware documentation")
    pdf.setTitle("STIFF hardware guide | ALOHA gripper and sensorized YCB objects")
    pdf.setAuthor("STIFF authors")
    pdf.setSubject("Build two six-section STIFF fingers and fit a force/torque sensor inside modified YCB objects")
    overview()
    printing()
    assembly_page(3, "Fit the rail and first mount",
        "Install the shared rail once. Steps 2 to 8 describe one finger and its carriage.", [
        ("Secure the rail from above",
         "Remove the original guide supports and keep the M2.5 T-nuts. Fit one M3 heat-set insert into each printed end block. Align the rail holes with the inserts and tighten both bolts from above.",
         "2 M3 bolts and 2 inserts for the rail"),
        ("Slide on the carriage",
         "Align the carriage with an open end of the rail. As you slide the carriage on, let the rail push out the plastic retainer so the bearing balls stay inside.",
         "1 carriage per finger"),
        ("Attach the adapter",
         "Align the four adapter holes with the carriage. Secure the adapter with four M3 bolts. Use the central M3 bolt and nut to connect the adapter to the gripper drive link.",
         "5 M3 bolts and 1 M3 nut"),
        ("Seat the finger mount",
         "Place the mount over the adapter. Its four pockets should clear the carriage bolt heads. Check that the mount sits flat, then fasten it from below.",
         "2 M3 bolts"),
        ], ("Check the rail before adding the flexible sections",
            "Move the carriage along the rail. If it catches, check that the rail sits squarely on both blocks and the bolt heads clear the carriage."))
    assembly_page(4, "Assemble both fingers",
        "Build the first finger on its mount, then repeat the sequence at the opposite end of the rail.", [
        ("Insert the six sections",
         "Slide the T-shaped bases into the mount from the side, one at a time. Face all six taped walls in the same direction. Check for a 1 mm gap between adjacent flexible walls.",
         "6 TPU sections per finger"),
        ("Fit the back-wall holders",
         "Slide holder A onto one end of the mount and holder B onto the other. Both holders should close the slots and support the back wall.",
         "1 holder A and 1 holder B per finger"),
        ("Tighten the holder bolts",
         "Slide one M2.5 T-nut into the slot at each end of the finger mount. Tighten an M2.5 bolt through the recess in each back-wall holder into its T-nut.",
         "2 M2.5 bolts and 2 M2.5 T-nuts"),
        ("Connect the back walls",
         "Seat the lower pair in the holders. Fit the other two pairs in the middle and upper notches, clear of the ribs (101010). Only the lower pair attaches to the holders. Use two bolts and nuts per pair.",
         "6 M2 bolts and 6 M2 nuts"),
        ("Build the second finger",
         "Repeat steps 2 to 8 from the other end of the rail. Turn the second assembly 180° relative to the first so the taped surfaces face each other.",
         "1 shared rail and 2 opposing fingers"),
        ], ("Final fit check",
            "Each finger should span 23 mm across its six 3 mm sections and five 1 mm gaps. Check that the sections can flex individually and the tape stays clear of the gaps."),
        first=5, pitch=114, width=154)
    dataset_objects()
    pdf.save()
    svg = renderSVG.drawToString(rail_diagram())
    svg = svg.replace("<title>...</title>", "<title>STIFF rail mounting</title>")
    svg = svg.replace("<desc>...</desc>", "<desc>M3 bolts pass down through the rail into the end blocks.</desc>")
    svg = svg.replace("font-family: Helvetica-Bold;", "font-family: Arial, sans-serif; font-weight: bold;")
    (IMAGES / "assembly/rail-mount.svg").write_text(svg, encoding="utf-8", newline="\n")
    # Preserve the original archive entries when refreshing the offline guide.
    entry = "STIFF_CAD/" + GUIDE.name
    new = ZIP.with_suffix(".tmp.zip")
    with ZipFile(ZIP) as src, ZipFile(new, "w", ZIP_DEFLATED, compresslevel=9) as dst:
        for info in src.infolist():
            if info.filename != entry:
                dst.writestr(info, src.read(info))
        dst.write(GUIDE, entry)
    new.replace(ZIP)
    # Keep the mixed-unit whole-object references separate from the print files.
    new = OBJECT_ZIP.with_suffix(".tmp.zip")
    with ZipFile(new, "w", ZIP_DEFLATED, compresslevel=6) as dst:
        dst.write(GUIDE, "STIFF_Objects/" + GUIDE.name)
        for label, first, second in OBJECT_FILES:
            for filename in (first, second):
                dst.write(ROOT / "static/cad/objects" / filename, f"STIFF_Objects/{label}/{filename}")
    new.replace(OBJECT_ZIP)


if __name__ == "__main__":
    build()
