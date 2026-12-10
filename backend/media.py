import os
import tempfile

import cv2
import numpy as np
from fpdf import FPDF
from PIL import Image


def create_blueprint(image_pil, blur_k=21):
    img_np = np.array(image_pil.convert("RGB"))
    gray = cv2.cvtColor(img_np, cv2.COLOR_RGB2GRAY)
    inverted = 255 - gray
    blurred = cv2.GaussianBlur(inverted, (blur_k, blur_k), 0)
    sketch = cv2.divide(gray, 255 - blurred, scale=256.0)
    blueprint = np.stack([sketch * 0.85, sketch * 0.92, sketch], axis=2).astype(np.uint8)
    return Image.fromarray(blueprint)


def create_3d_depth_view(image_pil, shift=12):
    img_np = np.array(image_pil.convert("RGB"))
    r, g, b = img_np[:, :, 0], img_np[:, :, 1], img_np[:, :, 2]
    r_shifted = np.roll(r, -shift, axis=1)
    g_shifted = np.roll(g, shift, axis=1)
    b_shifted = np.roll(b, shift, axis=1)
    anaglyph = np.stack([r_shifted, g_shifted, b_shifted], axis=2)
    return Image.fromarray(anaglyph)


def pdf_safe(value):
    return str(value).encode("latin-1", "replace").decode("latin-1")


def build_property_brochure(org_img, blueprint_img, threed_img, prop_row):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_fill_color(30, 58, 138)
    pdf.rect(0, 0, 210, 28, "F")
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Arial", style="B", size=16)
    pdf.cell(200, 10, txt="Property Brochure", ln=True, align="L")
    pdf.set_font("Arial", style="B", size=11)
    pdf.cell(
        0,
        6,
        pdf_safe(f"ID: {prop_row['ID']} | Location: {prop_row['Location']} | Price: Rs. {prop_row['Price (Lakhs)']} Lakhs"),
        ln=True,
        align="L",
    )

    pdf.set_text_color(0, 0, 0)
    pdf.ln(10)

    with tempfile.TemporaryDirectory() as tmpdir:
        orig_p = os.path.join(tmpdir, "orig.jpg")
        blue_p = os.path.join(tmpdir, "blue.jpg")
        threed_p = os.path.join(tmpdir, "3d.jpg")

        org_img.convert("RGB").save(orig_p)
        blueprint_img.convert("RGB").save(blue_p)
        threed_img.convert("RGB").save(threed_p)

        pdf.set_xy(10, 35)
        pdf.set_font("Arial", "B", 12)
        pdf.cell(0, 8, "1. Actual Site Photograph", ln=True)
        pdf.image(orig_p, w=115)
        pdf.ln(4)

        pdf.cell(0, 8, "2. Structural Line / Blueprint View", ln=True)
        pdf.image(blue_p, w=115)

        pdf.add_page()
        pdf.cell(0, 10, "3. 3D Stereoscopic Depth Preview", ln=True)
        pdf.image(threed_p, w=140)

        out_path = os.path.join(tmpdir, "brochure.pdf")
        pdf.output(out_path)
        with open(out_path, "rb") as f:
            return f.read()