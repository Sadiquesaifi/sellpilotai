import io
import json
import base64
from pathlib import Path

import pandas as pd
import streamlit as st
import qrcode
from PIL import Image
from pypdf import PdfReader, PdfWriter, Transformation
from reportlab.pdfgen import canvas
from reportlab.lib.units import mm, inch
from reportlab.lib.utils import ImageReader
from reportlab.graphics.barcode import code128
from reportlab.pdfbase.pdfmetrics import stringWidth

APP_DIR = Path(__file__).parent
PROFILE_FILE = APP_DIR / "printer_profiles.json"

st.set_page_config(
    page_title="SellPilot AI | Print Studio",
    page_icon="🏷️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
:root { color-scheme: light; }
.block-container {max-width: 1380px; padding-top: 1.1rem; padding-bottom: 3rem;}
[data-testid="stSidebar"] {background: #101827;}
[data-testid="stSidebar"] * {color: #e5e7eb;}
[data-testid="stSidebar"] .stRadio label {padding: .35rem .2rem;}
.sp-hero {
  background: linear-gradient(115deg,#101827 0%,#172554 55%,#2563eb 100%);
  color:white; padding:25px 28px; border-radius:18px; margin-bottom:18px;
}
.sp-hero h1 {font-size:30px; margin:0; color:white;}
.sp-hero p {color:#dbeafe; margin:6px 0 0 0;}
.sp-card {
  background: #ffffff; border:1px solid #e5e7eb; border-radius:15px;
  padding:17px 18px; min-height:105px;
}
.sp-card .k {font-size:12px; color:#64748b; text-transform:uppercase; letter-spacing:.05em;}
.sp-card .v {font-size:25px; font-weight:750; color:#0f172a; margin-top:5px;}
.sp-card .d {font-size:12px; color:#64748b; margin-top:2px;}
.sp-section {font-size:19px; font-weight:700; color:#0f172a; margin:8px 0 12px;}
.sp-muted {font-size:13px; color:#64748b;}
.stButton>button, .stDownloadButton>button {border-radius:9px; font-weight:600;}
div[data-testid="stMetric"] {background:#f8fafc; border:1px solid #e5e7eb; padding:12px; border-radius:12px;}
</style>
""", unsafe_allow_html=True)

def load_profiles():
    if PROFILE_FILE.exists():
        try:
            data = json.loads(PROFILE_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data:
                return data
        except Exception:
            pass
    return {
        "Default 4×6": {"preset": "4 × 6 inch", "width_mm": 101.6, "height_mm": 152.4},
        "100×150 mm": {"preset": "100 × 150 mm", "width_mm": 100.0, "height_mm": 150.0},
    }

def save_profiles(profiles):
    PROFILE_FILE.write_text(json.dumps(profiles, indent=2), encoding="utf-8")

if "profiles" not in st.session_state:
    st.session_state.profiles = load_profiles()
if "latest_pdf" not in st.session_state:
    st.session_state.latest_pdf = None
if "latest_name" not in st.session_state:
    st.session_state.latest_name = "sellpilot_output.pdf"

def size_points(preset, custom_w=100.0, custom_h=150.0):
    sizes = {
        "4 × 6 inch": (4 * inch, 6 * inch),
        "100 × 150 mm": (100 * mm, 150 * mm),
        "100 × 100 mm": (100 * mm, 100 * mm),
        "80 × 100 mm": (80 * mm, 100 * mm),
        "50 × 30 mm": (50 * mm, 30 * mm),
        "Custom": (custom_w * mm, custom_h * mm),
    }
    return sizes[preset]

def points_to_mm(w, h):
    return round(float(w) / mm, 2), round(float(h) / mm, 2)

def pdf_page_sizes(upload):
    reader = PdfReader(upload)
    out = []
    for i, page in enumerate(reader.pages):
        box = page.mediabox
        w, h = points_to_mm(float(box.width), float(box.height))
        out.append({"page": i + 1, "width_mm": w, "height_mm": h})
    return out

def fit_text(c, value, x, y, max_width, font="Helvetica", start=9, minimum=5.5):
    value = str(value or "")
    size = start
    while size > minimum and stringWidth(value, font, size) > max_width:
        size -= .5
    c.setFont(font, size)
    c.drawString(x, y, value[:180])

def qr_reader(value):
    qr = qrcode.QRCode(box_size=5, border=1)
    qr.add_data(str(value or " "))
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white").convert("RGB")
    b = io.BytesIO()
    img.save(b, format="PNG")
    b.seek(0)
    return ImageReader(b)

def draw_shipping(c, w, h, row):
    pad = 6 * mm
    c.setLineWidth(.8)
    c.rect(pad, pad, w-2*pad, h-2*pad)
    c.setFont("Helvetica-Bold", 12)
    c.drawString(pad+3*mm, h-pad-8*mm, "SHIP TO")
    fit_text(c, row.get("customer_name", "Customer"), pad+3*mm, h-pad-16*mm,
             w-2*pad-6*mm, font="Helvetica-Bold", start=10)
    address = str(row.get("address", ""))
    lines = [address[i:i+46] for i in range(0, len(address), 46)][:4]
    y = h-pad-23*mm
    for line in lines:
        fit_text(c, line, pad+3*mm, y, w-2*pad-6*mm, start=8)
        y -= 4*mm
    c.line(pad, y-1*mm, w-pad, y-1*mm)
    y -= 8*mm
    c.setFont("Helvetica-Bold", 8)
    c.drawString(pad+3*mm, y, "ORDER ID")
    fit_text(c, row.get("order_id", "—"), pad+27*mm, y, w-2*pad-30*mm, start=8)
    y -= 6*mm
    c.drawString(pad+3*mm, y, "PINCODE")
    fit_text(c, row.get("pincode", "—"), pad+27*mm, y, w-2*pad-30*mm, start=8)
    y -= 6*mm
    tracking = str(row.get("tracking_number", "")).strip()
    if tracking:
        c.drawString(pad+3*mm, y, "AWB")
        fit_text(c, tracking, pad+27*mm, y, w-2*pad-30*mm, start=8)
        y -= 7*mm
    code = tracking or str(row.get("order_id", "ORDER"))
    try:
        barcode = code128.Code128(code, barHeight=max(10*mm, min(20*mm, h*.15)), barWidth=.4)
        barcode.drawOn(c, pad+3*mm, max(pad+10*mm, y-22*mm))
    except Exception:
        pass
    if code:
        c.drawImage(qr_reader(code), w-pad-17*mm, pad+3*mm, 15*mm, 15*mm)
    c.setFont("Helvetica", 5.5)
    c.drawString(pad+3*mm, pad+3*mm, "SellPilot AI • Print Studio")

def draw_product(c, w, h, row):
    pad = 3.5 * mm
    c.setLineWidth(.7)
    c.roundRect(pad, pad, w-2*pad, h-2*pad, 2*mm)
    name = str(row.get("product_name", "Product"))
    fit_text(c, name, pad+2*mm, h-pad-6*mm, w-2*pad-4*mm,
             font="Helvetica-Bold", start=9, minimum=5)
    sku = str(row.get("sku", ""))
    fit_text(c, f"SKU: {sku}", pad+2*mm, h-pad-12*mm, w-2*pad-4*mm, start=7)
    price = str(row.get("price", "")).strip()
    if price:
        fit_text(c, f"Rs. {price}", pad+2*mm, h-pad-19*mm, w-2*pad-4*mm,
                 font="Helvetica-Bold", start=10)
    try:
        barcode = code128.Code128(sku or name[:25], barHeight=max(7*mm, min(13*mm, h*.22)), barWidth=.35)
        barcode.drawOn(c, pad+2*mm, pad+4*mm)
    except Exception:
        pass

def make_label_pdf(rows, kind, preset, custom_w, custom_h):
    w, h = size_points(preset, custom_w, custom_h)
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(w, h))
    for row in rows:
        if kind == "Shipping labels":
            draw_shipping(c, w, h, row)
        else:
            draw_product(c, w, h, row)
        c.showPage()
    c.save()
    return buf.getvalue()

def resize_pdf(upload, preset, custom_w, custom_h, mode="Fit inside"):
    target_w, target_h = size_points(preset, custom_w, custom_h)
    reader = PdfReader(upload)
    writer = PdfWriter()
    for page in reader.pages:
        old_w = float(page.mediabox.width)
        old_h = float(page.mediabox.height)
        if mode == "Fill page (may crop)":
            scale = max(target_w / old_w, target_h / old_h)
        else:
            scale = min(target_w / old_w, target_h / old_h)
        tx = (target_w - old_w * scale) / 2
        ty = (target_h - old_h * scale) / 2
        page.add_transformation(Transformation().scale(scale).translate(tx, ty))
        page.mediabox.lower_left = (0, 0)
        page.mediabox.upper_right = (target_w, target_h)
        page.cropbox.lower_left = (0, 0)
        page.cropbox.upper_right = (target_w, target_h)
        writer.add_page(page)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()

def make_alignment_pdf(preset, cw, ch):
    w, h = size_points(preset, cw, ch)
    b = io.BytesIO()
    c = canvas.Canvas(b, pagesize=(w, h))
    c.setLineWidth(.5)
    c.rect(3*mm, 3*mm, w-6*mm, h-6*mm)
    c.line(w/2, 3*mm, w/2, h-3*mm)
    c.line(3*mm, h/2, w-3*mm, h/2)
    c.setFont("Helvetica-Bold", 10)
    c.drawCentredString(w/2, h-12*mm, "SELLPILOT PRINT ALIGNMENT TEST")
    c.setFont("Helvetica", 7)
    c.drawCentredString(w/2, h/2+4*mm, f"Target: {points_to_mm(w,h)[0]} × {points_to_mm(w,h)[1]} mm")
    c.drawCentredString(w/2, h/2-4*mm, "Print at 100% / Actual Size")
    for x in [5*mm, w-5*mm]:
        for y in [5*mm, h-5*mm]:
            c.circle(x, y, 1.5*mm)
    c.save()
    return b.getvalue()

def preview_pdf(pdf_bytes, height=650):
    encoded = base64.b64encode(pdf_bytes).decode("ascii")
    st.components.v1.html(
        f'<iframe src="data:application/pdf;base64,{encoded}" width="100%" height="{height}px" style="border:1px solid #e5e7eb;border-radius:12px;" type="application/pdf"></iframe>',
        height=height+15,
        scrolling=True,
    )

def download_output(pdf_bytes, filename, key):
    st.download_button("⬇️ Download print-ready PDF", pdf_bytes, file_name=filename,
                       mime="application/pdf", use_container_width=True, key=key)

with st.sidebar:
    st.markdown("## 🏷️ SellPilot AI")
    st.caption("PRINT STUDIO  /  V2.0")
    st.divider()
    page = st.radio("WORKSPACE", ["Overview", "Create Labels", "Resize PDF", "Printer Profiles", "Alignment Test"], label_visibility="visible")
    st.divider()
    st.caption("Premium Print Studio")
    st.caption("Build • Preview • Print")

st.markdown("""
<div class="sp-hero">
  <h1>Print Studio</h1>
  <p>Make thermal printing simple — create, resize, preview and prepare labels in one place.</p>
</div>
""", unsafe_allow_html=True)

if page == "Overview":
    st.markdown('<div class="sp-section">Your print workspace</div>', unsafe_allow_html=True)
    c1,c2,c3 = st.columns(3)
    with c1:
        st.markdown('<div class="sp-card"><div class="k">Label tools</div><div class="v">2</div><div class="d">Shipping + product stickers</div></div>', unsafe_allow_html=True)
    with c2:
        st.markdown('<div class="sp-card"><div class="k">Thermal presets</div><div class="v">5+</div><div class="d">Common sizes + custom dimensions</div></div>', unsafe_allow_html=True)
    with c3:
        st.markdown('<div class="sp-card"><div class="k">PDF workflow</div><div class="v">Ready</div><div class="d">Generate, resize, preview, download</div></div>', unsafe_allow_html=True)
    st.write("")
    st.markdown("### Quick actions")
    a,b,c = st.columns(3)
    with a:
        if st.button("🚚 Create shipping labels", use_container_width=True):
            st.session_state["nav_override"] = "Create Labels"
            st.rerun()
    with b:
        if st.button("📄 Resize an existing PDF", use_container_width=True):
            st.session_state["nav_override"] = "Resize PDF"
            st.rerun()
    with c:
        if st.button("🖨️ Alignment test", use_container_width=True):
            st.session_state["nav_override"] = "Alignment Test"
            st.rerun()
    st.info("Tip: Start with one test label. In your printer dialog choose Actual Size / 100% and turn off Fit to Page.")
    st.markdown("### Phase 2 capabilities")
    st.write("Automatic PDF dimension detection • Batch CSV labels • Saved printer profiles • Alignment test sheet")

elif page == "Create Labels":
    st.markdown('<div class="sp-section">Create shipping labels & product stickers</div>', unsafe_allow_html=True)
    kind = st.radio("Label type", ["Shipping labels", "Product stickers"], horizontal=True)
    pcol1,pcol2 = st.columns([2,1])
    with pcol1:
        preset = st.selectbox("Thermal size", ["4 × 6 inch", "100 × 150 mm", "100 × 100 mm", "80 × 100 mm", "50 × 30 mm", "Custom"])
    with pcol2:
        if preset == "Custom":
            cw = st.number_input("Width (mm)", 20.0, 300.0, 100.0, 1.0)
            ch = st.number_input("Height (mm)", 20.0, 300.0, 150.0, 1.0)
        else:
            cw,ch = 100.0,150.0
            st.metric("Selected size", preset)
    st.markdown("#### Enter label details")
    if kind == "Shipping labels":
        with st.form("ship_form_v2"):
            x,y = st.columns(2)
            with x:
                customer = st.text_input("Customer name", "Aman Kumar")
                order_id = st.text_input("Order ID", "SP-10001")
                pincode = st.text_input("Pincode", "110001")
            with y:
                tracking = st.text_input("Tracking / AWB number", "AWB123456789")
                address = st.text_area("Delivery address", "House 12, Main Road, New Delhi")
            make_one = st.form_submit_button("Generate single label", type="primary", use_container_width=True)
        row = {"customer_name":customer,"order_id":order_id,"pincode":pincode,"tracking_number":tracking,"address":address}
        csv_file = st.file_uploader("Or upload batch CSV (customer_name, address, order_id, pincode, tracking_number)", type=["csv"], key="ship_csv_v2")
    else:
        with st.form("product_form_v2"):
            x,y = st.columns(2)
            with x:
                product_name = st.text_input("Product name", "Cotton T-Shirt")
                sku = st.text_input("SKU / barcode value", "TSHIRT-BLK-M")
            with y:
                price = st.text_input("Price (₹)", "499")
                quantity = st.number_input("Sticker quantity", 1, 500, 1)
            make_one = st.form_submit_button("Generate product stickers", type="primary", use_container_width=True)
        row = {"product_name":product_name,"sku":sku,"price":price}
        csv_file = st.file_uploader("Or upload batch CSV (product_name, sku, price)", type=["csv"], key="product_csv_v2")
    if make_one:
        rows = [row] * int(quantity) if kind == "Product stickers" else [row]
        pdf = make_label_pdf(rows, kind, preset, cw, ch)
        st.session_state.latest_pdf = pdf
        st.session_state.latest_name = "sellpilot_shipping_labels.pdf" if kind == "Shipping labels" else "sellpilot_product_stickers.pdf"
        st.success(f"Created {len(rows)} page(s).")
    if st.button("Generate batch PDF from CSV", type="secondary", disabled=csv_file is None):
        try:
            df = pd.read_csv(csv_file).fillna("")
            rows = df.to_dict(orient="records")
            required = ["customer_name","address","order_id"] if kind == "Shipping labels" else ["product_name","sku"]
            missing = [x for x in required if x not in df.columns]
            if missing:
                st.error("Missing CSV columns: " + ", ".join(missing))
            elif not rows:
                st.warning("CSV has no rows.")
            else:
                pdf = make_label_pdf(rows, kind, preset, cw, ch)
                st.session_state.latest_pdf = pdf
                st.session_state.latest_name = "sellpilot_batch_labels.pdf"
                st.success(f"Created {len(rows)} label page(s) from CSV.")
        except Exception as exc:
            st.error(f"CSV could not be processed: {exc}")
    if st.session_state.latest_pdf:
        st.markdown("#### Live PDF preview")
        preview_pdf(st.session_state.latest_pdf, 620)
        download_output(st.session_state.latest_pdf, st.session_state.latest_name, "download_created_v2")
        st.caption("Print at 100% / Actual Size. Disable Fit to Page. Always test one label first.")

elif page == "Resize PDF":
    st.markdown('<div class="sp-section">Smart PDF thermal resizer</div>', unsafe_allow_html=True)
    st.write("Upload an existing courier or marketplace PDF. We detect the source page dimensions and show them before resizing.")
    upload = st.file_uploader("Upload existing PDF", type=["pdf"], key="source_pdf_v2")
    if upload:
        try:
            sizes = pdf_page_sizes(upload)
            first = sizes[0]
            m1,m2,m3 = st.columns(3)
            m1.metric("Pages detected", len(sizes))
            m2.metric("First page width", f"{first['width_mm']} mm")
            m3.metric("First page height", f"{first['height_mm']} mm")
            with st.expander("View page dimensions"):
                st.dataframe(pd.DataFrame(sizes), use_container_width=True, hide_index=True)
            upload.seek(0)
            target = st.selectbox("Target thermal size", ["4 × 6 inch", "100 × 150 mm", "100 × 100 mm", "80 × 100 mm", "50 × 30 mm", "Custom"])
            if target == "Custom":
                x,y = st.columns(2)
                with x: tw = st.number_input("Target width (mm)", 20.0, 300.0, 100.0)
                with y: th = st.number_input("Target height (mm)", 20.0, 300.0, 150.0)
            else:
                tw,th = 100.0,150.0
            mode = st.radio("Resize method", ["Fit inside", "Fill page (may crop)"], horizontal=True,
                            help="Fit inside preserves all content. Fill page fills the paper but may crop edges.")
            if st.button("Detect & resize PDF", type="primary"):
                result = resize_pdf(upload, target, tw, th, mode)
                st.session_state.latest_pdf = result
                st.session_state.latest_name = "sellpilot_resized_thermal.pdf"
                st.success("PDF resized. Review the preview before printing.")
            if st.session_state.latest_pdf:
                st.markdown("#### Resized PDF preview")
                preview_pdf(st.session_state.latest_pdf, 620)
                download_output(st.session_state.latest_pdf, st.session_state.latest_name, "download_resized_v2")
        except Exception as exc:
            st.error(f"Could not read this PDF: {exc}")

elif page == "Printer Profiles":
    st.markdown('<div class="sp-section">Saved printer profiles</div>', unsafe_allow_html=True)
    st.write("Save your commonly used printer paper sizes so you don't need to configure them every time.")
    profiles = st.session_state.profiles
    if profiles:
        profile_df = pd.DataFrame([
            {"Profile": name, "Preset": data.get("preset"), "Width (mm)": data.get("width_mm"), "Height (mm)": data.get("height_mm")}
            for name,data in profiles.items()
        ])
        st.dataframe(profile_df, use_container_width=True, hide_index=True)
    else:
        st.info("No saved profiles yet.")
    st.markdown("#### Add a printer profile")
    with st.form("profile_form_v2"):
        name = st.text_input("Profile name", "My 4x6 Thermal Printer")
        preset = st.selectbox("Paper size", ["4 × 6 inch", "100 × 150 mm", "100 × 100 mm", "80 × 100 mm", "50 × 30 mm", "Custom"])
        if preset == "Custom":
            x,y = st.columns(2)
            with x: width = st.number_input("Width (mm)", 20.0, 300.0, 100.0)
            with y: height = st.number_input("Height (mm)", 20.0, 300.0, 150.0)
        else:
            width,height = points_to_mm(*size_points(preset))
        saved = st.form_submit_button("Save printer profile", type="primary")
    if saved:
        if not name.strip():
            st.error("Please enter a profile name.")
        else:
            st.session_state.profiles[name.strip()] = {"preset":preset,"width_mm":float(width),"height_mm":float(height)}
            save_profiles(st.session_state.profiles)
            st.success(f"Saved profile: {name}")
            st.rerun()
    if profiles:
        delete_name = st.selectbox("Choose profile to delete", list(profiles.keys()))
        if st.button("Delete selected profile"):
            st.session_state.profiles.pop(delete_name, None)
            save_profiles(st.session_state.profiles)
            st.success("Profile deleted.")
            st.rerun()
    st.caption("Profiles are saved locally in printer_profiles.json on this computer. They are not yet synced between SaaS users.")

elif page == "Alignment Test":
    st.markdown('<div class="sp-section">Thermal printer alignment test</div>', unsafe_allow_html=True)
    st.write("Print this test page to check the printer's paper size, margins and alignment before printing real labels.")
    preset = st.selectbox("Test paper size", ["4 × 6 inch", "100 × 150 mm", "100 × 100 mm", "80 × 100 mm", "50 × 30 mm", "Custom"], key="align_size_v2")
    if preset == "Custom":
        x,y = st.columns(2)
        with x: cw = st.number_input("Width (mm)", 20.0, 300.0, 100.0, key="align_w_v2")
        with y: ch = st.number_input("Height (mm)", 20.0, 300.0, 150.0, key="align_h_v2")
    else:
        cw,ch = 100.0,150.0
    if st.button("Generate alignment test PDF", type="primary"):
        st.session_state.latest_pdf = make_alignment_pdf(preset,cw,ch)
        st.session_state.latest_name = "sellpilot_alignment_test.pdf"
    if st.session_state.latest_pdf:
        preview_pdf(st.session_state.latest_pdf, 580)
        download_output(st.session_state.latest_pdf, st.session_state.latest_name, "download_alignment_v2")
    st.warning("Printer alignment depends on the printer driver and physical calibration. Use Actual Size / 100% and print a test page before a batch.")

st.divider()
st.caption("SellPilot AI Print Studio V2 • Prototype build • Use authorised shipment data and official carrier labels for real orders.")
