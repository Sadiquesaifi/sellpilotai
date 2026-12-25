# SellPilot AI Print Studio — Phase 2 (V2)

## What's new
- Premium sidebar dashboard and workspace navigation.
- Shipping label and product sticker creation.
- Batch PDF generation from CSV.
- Automatic detection of existing PDF page dimensions.
- Thermal PDF resizing with `Fit inside` and `Fill page (may crop)` modes.
- Saved local printer profiles.
- Thermal printer alignment test PDF.
- In-app PDF preview and download.

## Install and run (Windows / VS Code PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python -m streamlit run app.py
```

If you already have the V1 folder, make a backup first. Then replace its `app.py` and `requirements.txt` with the files from this V2 package. Existing virtual environment can usually be reused; run `pip install -r requirements.txt` again.

## CSV formats

Shipping:
`customer_name,address,order_id,pincode,tracking_number`

Product:
`product_name,sku,price`

## Important notes
- This is a local prototype, not a production-ready multi-tenant SaaS.
- Printer profiles are stored locally in `printer_profiles.json`.
- It does not yet connect to Amazon, Flipkart, Meesho, Shopify or courier APIs.
- Resizing scales the existing PDF proportionally; it does not inspect/rebuild the semantic parts of a courier label.
- `Fill page (may crop)` can crop content. Prefer `Fit inside` for official shipping labels.
- Direct silent printing is not implemented. Browser print and printer driver settings remain necessary.
- Always print at Actual Size / 100% and test one label before batch printing.
- For production: add user accounts, per-business data isolation, cloud profile storage, secure file handling, audit logs, rate limits, billing, monitoring, and security/privacy review.
