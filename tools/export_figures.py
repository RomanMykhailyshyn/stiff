"""Export the paper figures used on the project page into web-sized images.

Usage (needs Pillow and PyMuPDF):
    python tools/export_figures.py [paper_dir] [out_dir]

Defaults: paper_dir = paper, out_dir = static/images/stiff
PDF plots are rasterised with the same crops the LaTeX source applies (trim=l b r t, in pt).
Photos are resized to at most MAX_W pixels wide and saved as progressive JPEG.
"""
import io
import os
import sys

import pymupdf
from PIL import Image, ImageOps

Image.MAX_IMAGE_PIXELS = None

PAPER = sys.argv[1] if len(sys.argv) > 1 else "paper"
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join("static", "images", "stiff")
FIG = os.path.join(PAPER, "Fig")
ANGLES = [0, 10, 20, 30, 40, 50]


def photo(src, dst, max_w=1600, quality=85, crop=None, size=None):
    """crop: (left, top, right, bottom) as fractions of the image; size: exact output (w, h)."""
    im = Image.open(os.path.join(FIG, src))
    im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA", "P"):
        bg = Image.new("RGB", im.size, "white")
        im = im.convert("RGBA")
        bg.paste(im, mask=im.split()[-1])
        im = bg
    else:
        im = im.convert("RGB")
    if crop:
        l, t, r, b = crop
        im = im.crop((round(l * im.width), round(t * im.height), round(r * im.width), round(b * im.height)))
    if size:
        im = im.resize(size, Image.LANCZOS)
    elif im.width > max_w:
        im = im.resize((max_w, round(im.height * max_w / im.width)), Image.LANCZOS)
    path = os.path.join(OUT, dst)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    im.save(path, "JPEG", quality=quality, optimize=True, progressive=True)


def plot(src, dst, trim=(0, 0, 0, 0), width_px=900, base=FIG):
    """Rasterise page 1 of a PDF; trim = (left, bottom, right, top) in pt, as in LaTeX."""
    doc = pymupdf.open(os.path.join(base, src))
    page = doc[0]
    r = page.rect
    l, b, rt, t = trim
    clip = pymupdf.Rect(r.x0 + l, r.y0 + t, r.x1 - rt, r.y1 - b)
    zoom = width_px / clip.width
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=clip, alpha=False)
    im = Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
    path = os.path.join(OUT, dst)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    # Quantising keeps line plots small while staying visually lossless.
    im.quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).save(
        path, "PNG", optimize=True
    )


def main():
    # Teaser / design
    photo("Orange_1.jpg", "teaser/orange.jpg", 1000)
    photo("Pear_1.jpg", "teaser/pear.jpg", 1000)
    photo("Fig_design_1.jpg", "design/design.jpg")
    photo("Fig3_2.jpg", "design/geometry_params.jpg", 1800)
    photo("Fig_hold_1.jpg", "design/holder.jpg")

    # Setup and evaluation criteria
    photo("Fig_3_4.jpg", "setup/setup.jpg", 1400)
    photo("fig4_1.png", "setup/criteria.jpg", 1800)

    # Parameter study
    plot("Fig6_1.pdf", "params/friction_h9.png")
    photo("Fig6_2.jpg", "params/friction_tape.jpg", 500)
    plot("Fig5_1.pdf", "params/friction_h3_force.png")
    plot("Fig5_2.pdf", "params/friction_h3_traj.png")
    plot("Fig7_1.pdf", "params/wall_force.png")
    plot("Fig7_2.pdf", "params/wall_traj.png")
    plot("Fig8_1.pdf", "params/width_force.png")
    plot("Fig8_2.pdf", "params/width_traj.png")
    plot("Fig9_1.pdf", "params/gap_0deg.png")
    plot("Fig9_2.pdf", "params/gap_30deg.png")
    plot("Fig10_2.pdf", "params/fasteners_force.png")
    photo("Fig10_4.jpg", "params/fasteners_setup.jpg", 900)

    # Finger comparison photos: 20 deg and 50 deg
    for key, a20, a50 in [
        ("festo", "20d_s_Festo_1.jpg", "Fig_dif_fing_F.jpg"),
        ("classic", "20d_Classic.jpg", "Fig_dif_fing_C.jpg"),
        ("solid", "20d_OG.jpg", "Fig_dif_fing_O.jpg"),
        ("sectional", "20d_OG_sect.jpg", "Fig_dif_fing_S.jpg"),
    ]:
        photo(a50, f"compare/{key}_50.jpg", 700)
        # The 20 deg photos are taller and have white strips at the sides: frame the finger
        # with the same aspect ratio as the 50 deg photo so both tabs show equal-size images.
        w50, h50 = Image.open(os.path.join(OUT, f"compare/{key}_50.jpg")).size
        W, H = ImageOps.exif_transpose(Image.open(os.path.join(FIG, a20))).size
        x0, x1, y0 = 0.14, 0.90, 0.165   # inside the white strips; fingers span about y = 0.22-0.72
        hf = (x1 - x0) * W * h50 / w50 / H
        photo(a20, f"compare/{key}_20.jpg", crop=(x0, y0, x1, y0 + hf), size=(w50, h50))
    for key, src in [("classic23", "Edit_all_c.jpg"), ("solid23", "Edit_all_our_s.jpg"), ("six", "Edit_all_our6.jpg")]:
        photo(os.path.join("Fingers", src), f"compare/wide_{key}.jpg", 1000)

    # Deformation viewer (appendix photos, 20 mm displacement)
    for key, prefix in [("festo", "F_20_"), ("classic", "Classic_"), ("solid", "Our_"), ("sectional", "Our6_20_")]:
        for a in ANGLES:
            photo(os.path.join("Fingers", f"{prefix}{a}.jpg"), f"deform/{key}_{a}.jpg", 1200)

    # Force-displacement viewer (6-DoF sensor)
    for a in ANGLES:
        for group in ("sectional", "compare", "wide"):
            for comp in ("x", "y", "z", "t"):
                plot(
                    os.path.join("Forces(6DoF)", f"{a}deg", f"Fig_{group}_{comp}_{a}deg.pdf"),
                    f"forces/{group}_{comp}_{a}.png",
                    trim=(20, 22, 25, 25),
                    width_px=640,
                )

    # Quasi-static contact-wrench model
    for comp in ("Fn_N", "Ft_N", "Mt_mNm"):
        photo(f"Fig_W03_PCHIP_coefficients_{comp}.jpg", f"model/pchip_{comp}.jpg", 1600)
        photo(f"Fig_W02_direct_fit_overlay_{comp}.png", f"model/fit_{comp}.jpg", 1600)

    # Gripping and holding on ALOHA
    photo("Aloha_meg_1.jpg", "grasp/setup.jpg", 1400)
    for i in range(1, 5):
        photo(f"Aloha_{i}.jpg", f"grasp/step_{i}.jpg", 611)
    photo(os.path.join("Grasping", "our_section_1.jpg"), "grasp/forces_time.jpg", 1240)
    plot(os.path.join("Grasping", "holding_angle.pdf"), "grasp/holding_angle.png", trim=(0, 0, 0, 55))
    plot(os.path.join("Grasping", "torque_angle.pdf"), "grasp/torque_angle.png", trim=(5, 0, 0, 55))

    # Human-subject study
    photo("Fig_obj.jpg", "hri/objects.jpg", 1800)
    photo("Fig_manip_ex.jpg", "hri/sequence.jpg", 1125)
    plot("boxplot_force_N.pdf", "hri/force_box.png", trim=(0, 50, 0, 40), width_px=1100)
    plot("boxplot_time_s.pdf", "hri/time_box.png", trim=(0, 50, 0, 40), width_px=1100)
    plot("nasa_tlx_radar.pdf", "hri/nasa_tlx.png", trim=(0, 35, 100, 50), width_px=800)
    photo("Fig_orange_F.jpg", "hri/orange_force.jpg", 1484)
    photo("Fig_pear_F.jpg", "hri/pear_force.jpg", 1484)
    photo("Fig_dip_g.jpg", "hri/banana_sequence.jpg", 1434)

    print("done ->", OUT)


if __name__ == "__main__":
    main()
