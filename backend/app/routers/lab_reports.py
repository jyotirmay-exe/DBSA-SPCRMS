import base64
import csv as csv_mod
import io
import json
from datetime import datetime

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from jinja2 import Environment, BaseLoader

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse, PlainTextResponse, StreamingResponse

from app.auth import CurrentUser, get_current_user, require_role
from app.db import get_pool

router = APIRouter(prefix="/lab-reports", tags=["lab-reports"])

# ── Default HTML/Jinja2 template ──────────────────────────────────────────────
# Stored in DB (report_template table); this is the in-code fallback.
DEFAULT_TEMPLATE = """\
<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
  @page { size: A4; margin: 2cm; }
  * { box-sizing: border-box; }
  body {
    font-family: Helvetica, Arial, Liberation Sans, sans-serif;
    color: #0f172a; font-size: 10pt; line-height: 1.5;
    margin: 0; padding: 0;
  }

  .page-break { page-break-before: always; }

  .report-title    { font-size: 20pt; font-weight: bold; text-align: center; margin: 0 0 2pt 0; }
  .report-subtitle { font-size: 10pt; color: #475569; text-align: center; margin: 0 0 10pt 0; }
  hr.thick { border: none; border-top: 2pt solid #0f172a; margin: 0 0 14pt 0; }
  hr.thin  { border: none; border-top: 0.5pt solid #e2e8f0; margin: 10pt 0; }

  h2 { font-size: 11pt; font-weight: bold; color: #0f172a; margin: 8pt 0 4pt 0; }

  table.info { width: 100%; border-collapse: collapse; }
  table.info td { padding: 3pt 0 4pt 0; font-size: 9pt; vertical-align: top; }
  table.info td.lbl { font-weight: bold; color: #475569; width: 22%; }
  table.info td.val { width: 28%; }

  table.result-card { width: 100%; border-collapse: collapse; border: 0.5pt solid #e2e8f0; }
  .result-accent { width: 7pt; background-color: {{ '#dc2626' if is_abnormal else '#16a34a' }}; }
  .result-body   { background-color: #f8fafc; padding: 10pt 12pt; }
  .rv      { font-size: 12pt; font-weight: bold; color: #0f172a; margin-bottom: 4pt; }
  .unit    { font-size: 10pt; color: #94a3b8; }
  .ref     { font-size: 8.5pt; color: #475569; margin-bottom: 3pt; }
  .rs      { font-size: 10pt; font-weight: bold;
             color: {{ '#dc2626' if is_abnormal else '#16a34a' }}; margin-bottom: 2pt; }
  .entered { font-size: 8.5pt; color: #475569; }

  .remarks-box  { border: 0.5pt solid #e2e8f0; background-color: #fafafa; }
  .remarks-line { height: 1cm; border-bottom: 0.3pt solid #e2e8f0; padding-left: 8pt; }

  table.auth { width: 100%; border-collapse: collapse; }
  .auth-cell { width: 48%; border: 0.5pt solid #e2e8f0;
               background-color: #fafafa; padding: 8pt 10pt; vertical-align: top; }
  .auth-gap  { width: 4%; }
  .auth-lbl  { font-size: 8pt; color: #94a3b8; }
  .auth-name { font-size: 10pt; font-weight: bold; color: #0f172a; margin: 2pt 0; }
  .auth-date { font-size: 8.5pt; color: #475569; }
  .sig-line  { border-top: 0.5pt solid #475569; padding-top: 2pt; padding-bottom: 0; margin-top: 0; }
  .sig-lbl   { font-size: 8pt; color: #94a3b8; }

  .footer    { font-size: 7pt; color: #94a3b8; text-align: center; margin-top: 10pt; }

  .pg-title  { font-size: 16pt; font-weight: bold; text-align: center; margin: 0 0 6pt 0; }

  .img-wrap     { text-align: center; margin-bottom: 8pt; }
  .img-wrap img { max-width: 100%; max-height: 22cm; }

  table.img-meta { width: 100%; border-collapse: collapse;
                   background-color: #f8fafc; border: 0.5pt solid #e2e8f0; }
  table.img-meta td { padding: 4pt 8pt; font-size: 8pt; }
  table.img-meta td.lbl { color: #94a3b8; font-weight: bold; width: 12%; }

  .ecg-wrap     { margin-bottom: 8pt; }
  .ecg-wrap img { width: 100%; }
  .ecg-meta     { font-size: 8pt; color: #475569; margin-top: 4pt; }
  .caption      { font-size: 8pt; color: #94a3b8; text-align: center; margin-bottom: 4pt; }
  .empty-note   { color: #94a3b8; font-size: 9pt; }
</style>
</head>
<body>

<!-- PAGE 1 — Details & Result -->
<div class="report-title">SPCRMS Laboratory Report</div>
<div class="report-subtitle">Smart Patient &amp; Clinical Record Management System</div>
<hr class="thick">

<h2>Patient</h2>
<table class="info">
  <tr>
    <td class="lbl">Name</td><td class="val">{{ patient_name }}</td>
    <td class="lbl">Gender</td><td class="val">{{ gender }}</td>
  </tr>
  <tr>
    <td class="lbl">DOB</td><td class="val">{{ date_of_birth }}</td>
    <td class="lbl">Patient ID</td><td class="val">{{ patient_id }}</td>
  </tr>
</table>

<h2>Investigation</h2>
<table class="info">
  <tr>
    <td class="lbl">Test</td><td class="val">{{ test_name }}</td>
    <td class="lbl">Type</td><td class="val">{{ test_type }}</td>
  </tr>
  <tr>
    <td class="lbl">Ordered By</td><td class="val">{{ ordered_by_name }}</td>
    <td class="lbl">Date</td><td class="val">{{ ordered_at }}</td>
  </tr>
  <tr>
    <td class="lbl">Status</td><td class="val">{{ status }}</td>
    <td class="lbl">Appt #</td><td class="val">{{ appointment_id }}</td>
  </tr>
</table>

<h2>Result</h2>
<table class="result-card">
  <tr>
    <td class="result-accent"></td>
    <td class="result-body">
      <div class="rv">{{ result_value }}{% if unit %} <span class="unit">{{ unit }}</span>{% endif %}</div>
      {% if reference_range %}<div class="ref">Reference range: {{ reference_range }}</div>{% endif %}
      <div class="rs">Status: {{ result_status }}</div>
      <div class="entered">Entered by {{ entered_by_name }} &middot; {{ entered_at }}</div>
    </td>
  </tr>
</table>

<h2>Clinical Remarks</h2>
<table style="width:100%; border-collapse:collapse; border: 0.5pt solid #e2e8f0; background-color:#fafafa;">
  <tr><td style="height:22pt; border-bottom:0.3pt solid #e2e8f0; padding-left:8pt;">&nbsp;</td></tr>
  <tr><td style="height:22pt; border-bottom:0.3pt solid #e2e8f0; padding-left:8pt;">&nbsp;</td></tr>
  <tr><td style="height:22pt; border-bottom:0.3pt solid #e2e8f0; padding-left:8pt;">&nbsp;</td></tr>
  <tr><td style="height:22pt; padding-left:8pt;">&nbsp;</td></tr>
</table>

<h2>Report Authorization</h2>
<table class="auth">
  <tr>
    <td class="auth-cell">
      <div class="auth-lbl">Ordered By</div>
      <div class="auth-name">{{ ordered_by_name }}</div>
      <div class="auth-date">Date: {{ ordered_at }}</div>
      <br><br>
      <div class="sig-line"><span class="sig-lbl">Signature</span></div>
    </td>
    <td class="auth-gap"></td>
    <td class="auth-cell">
      <div class="auth-lbl">Result Entered By</div>
      <div class="auth-name">{{ entered_by_name }}</div>
      <div class="auth-date">Date: {{ entered_at }}</div>
      <br><br>
      <div class="sig-line"><span class="sig-lbl">Signature</span></div>
    </td>
  </tr>
</table>

<div class="footer">SPCRMS &middot; Generated {{ generated_at }}</div>

<!-- PAGE 2 — Medical Images -->
<div class="page-break">
  <div class="pg-title">Medical Images</div>
  <hr class="thin">

  {% if images %}
    {% for img in images %}
    <div class="img-wrap">
      <img src="data:{{ img.mime_type }};base64,{{ img.base64_data }}">
    </div>
    <table class="img-meta">
      <tr>
        <td class="lbl">Modality</td><td>{{ img.modality }}</td>
        <td class="lbl">Body Part</td><td>{{ img.body_part }}</td>
        <td class="lbl">File</td><td>{{ img.file_name }}</td>
        <td class="lbl">Size</td><td>{{ img.size_kb }} KB</td>
      </tr>
    </table>
    <br>
    {% endfor %}
  {% else %}
    <p class="empty-note">No medical images attached to this investigation.</p>
  {% endif %}

  <div class="footer">SPCRMS &middot; Generated {{ generated_at }}</div>
</div>

<!-- PAGE 3 — ECG -->
<div class="page-break">
  <div class="pg-title">ECG Recording</div>
  <hr class="thin">

  {% if ecg_charts %}
    {% for ecg in ecg_charts %}
    <div class="ecg-wrap">
      <div class="caption">{{ ecg.file_name }}</div>
      <img src="data:image/png;base64,{{ ecg.base64_png }}">
      <div class="ecg-meta">
        Sample rate: {{ ecg.sample_rate }} Hz &middot; Duration: {{ ecg.duration_sec }} s
        &middot; Source: {{ ecg.source }} &middot; Leads: {{ ecg.leads }}
      </div>
    </div>
    <br>
    {% endfor %}
  {% else %}
    <p class="empty-note">No ECG recordings attached to this investigation.</p>
  {% endif %}

  <div class="footer">SPCRMS &middot; Generated {{ generated_at }}</div>
</div>

</body>
</html>
"""


# ── Helpers ───────────────────────────────────────────────────────────────────

def _ecg_to_base64(ecg_row: dict) -> str | None:
    raw = ecg_row.get("record_data")
    if not raw:
        return None
    try:
        times, mvs = [], []
        for i, row_v in enumerate(csv_mod.reader(bytes(raw).decode("utf-8").splitlines())):
            if i == 0:
                continue
            if len(row_v) >= 2:
                try:
                    times.append(float(row_v[0]) / 1000)
                    mvs.append(float(row_v[1]))
                except ValueError:
                    continue
        if not times:
            return None
        meta = ecg_row.get("metadata") or {}
        if isinstance(meta, str):
            meta = json.loads(meta)
        fig, ax = plt.subplots(figsize=(14, 3.5))
        ax.plot(times, mvs, linewidth=0.7, color="#34d399")
        ax.set_xlabel("Time (s)", fontsize=9, color="white")
        ax.set_ylabel("Lead II (mV)", fontsize=9, color="white")
        ax.set_title(
            f'Lead II  ·  {meta.get("sample_rate", "")} Hz'
            f'  ·  {meta.get("duration_sec", "")} s'
            f'  ·  Source: {meta.get("source", "N/A")}',
            fontsize=10, color="white", pad=8,
        )
        ax.set_facecolor("#0f172a")
        fig.patch.set_facecolor("#1e293b")
        ax.tick_params(colors="#94a3b8", labelsize=8)
        for sp in ax.spines.values():
            sp.set_color("#334155")
        ax.grid(True, color="#1e3a5f", linewidth=0.4, alpha=0.6)
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=130, bbox_inches="tight", facecolor=fig.get_facecolor())
        plt.close(fig)
        buf.seek(0)
        return base64.b64encode(buf.read()).decode()
    except Exception:
        return None


def _build_context(inv: dict, result: dict, images: list, ecgs: list) -> dict:
    unit = (result.get("unit") or "").strip().lstrip("-").strip()

    img_ctx = []
    for img_row in images:
        meta = img_row.get("metadata") or {}
        if isinstance(meta, str):
            meta = json.loads(meta)
        raw = img_row.get("image_data")
        if raw:
            img_ctx.append({
                "base64_data": base64.b64encode(bytes(raw)).decode(),
                "mime_type":   meta.get("mime_type", "image/jpeg"),
                "file_name":   meta.get("file_name", "image"),
                "modality":    meta.get("modality", "X-Ray"),
                "body_part":   meta.get("body_part", "—"),
                "size_kb":     round((meta.get("file_size_bytes") or 0) / 1024, 1),
            })

    ecg_ctx = []
    for ecg_row in ecgs:
        meta = ecg_row.get("metadata") or {}
        if isinstance(meta, str):
            meta = json.loads(meta)
        b64 = _ecg_to_base64(ecg_row)
        if b64:
            leads = meta.get("leads_available")
            ecg_ctx.append({
                "base64_png":  b64,
                "file_name":   meta.get("original_file", meta.get("file_name", "ECG")),
                "sample_rate": meta.get("sample_rate", ""),
                "duration_sec":meta.get("duration_sec", ""),
                "source":      meta.get("source", "N/A"),
                "leads":       ", ".join(leads) if isinstance(leads, list) else str(leads or ""),
            })

    return {
        "patient_name":    inv.get("patient_name", ""),
        "gender":          inv.get("gender", ""),
        "date_of_birth":   str(inv.get("date_of_birth", "")),
        "patient_id":      str(inv.get("patient_id", "")),
        "test_name":       inv.get("test_name", ""),
        "test_type":       inv.get("test_type", ""),
        "ordered_by_name": inv.get("ordered_by_name", ""),
        "ordered_at":      str(inv.get("ordered_at", ""))[:10],
        "status":          inv.get("status", ""),
        "appointment_id":  str(inv.get("appointment_id", "")),
        "result_value":    result.get("result_value", ""),
        "unit":            unit,
        "reference_range": result.get("reference_range") or "",
        "result_status":   result.get("result_status", ""),
        "entered_by_name": result.get("entered_by_name", ""),
        "entered_at":      str(result.get("entered_at", ""))[:10],
        "is_abnormal":     result.get("result_status") == "Abnormal",
        "images":          img_ctx,
        "ecg_charts":      ecg_ctx,
        "generated_at":    datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
    }


async def _get_template(pool) -> str:
    try:
        row = await pool.fetchrow(
            "SELECT html_content FROM report_template WHERE is_active = TRUE ORDER BY template_id DESC LIMIT 1"
        )
        if row and row["html_content"] != "__PENDING_PYTHON_SEED__":
            return row["html_content"]
        # upsert the real template so future calls read from DB
        if row:
            await pool.execute(
                "UPDATE report_template SET html_content = $1 WHERE template_id = $2",
                DEFAULT_TEMPLATE, row["template_id"],
            )
        else:
            await pool.execute(
                "INSERT INTO report_template (name, description, html_content) VALUES ($1,$2,$3)",
                "Default", "Standard 3-page SPCRMS lab report", DEFAULT_TEMPLATE,
            )
    except Exception:
        pass
    return DEFAULT_TEMPLATE


def _render_pdf(html_str: str) -> bytes:
    from xhtml2pdf import pisa
    buf = io.BytesIO()
    result = pisa.CreatePDF(src=html_str, dest=buf)
    if result.err:
        raise RuntimeError(f"xhtml2pdf error: {result.err}")
    return buf.getvalue()


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("/template", response_class=PlainTextResponse)
async def get_template_source(current_user: CurrentUser = Depends(get_current_user)):
    """Return the raw Jinja2 HTML template stored in the DB."""
    pool = await get_pool()
    tpl = await _get_template(pool)
    return PlainTextResponse(tpl, media_type="text/plain; charset=utf-8")


@router.get("/template/preview", response_class=HTMLResponse)
async def preview_template(current_user: CurrentUser = Depends(get_current_user)):
    """Render the template with dummy data and return as HTML (browser-viewable)."""
    pool = await get_pool()
    tpl = await _get_template(pool)
    dummy_ctx = {
        "patient_name": "Demo Patient", "gender": "Female",
        "date_of_birth": "1990-01-15", "patient_id": "0",
        "test_name": "Echocardiogram", "test_type": "Cardiology",
        "ordered_by_name": "Dr. Demo", "ordered_at": "2026-11-28",
        "status": "Completed", "appointment_id": "0",
        "result_value": "EF 48%, mild LV systolic dysfunction",
        "unit": "", "reference_range": "> 55%",
        "result_status": "Abnormal", "is_abnormal": True,
        "entered_by_name": "Lab Tech Demo", "entered_at": "2026-11-28",
        "images": [], "ecg_charts": [],
        "generated_at": datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
    }
    env = Environment(loader=BaseLoader())
    html = env.from_string(tpl).render(**dummy_ctx)
    return HTMLResponse(html)


@router.post("/generate/{investigation_id}", status_code=201)
async def generate_report(
    investigation_id: int,
    current_user: CurrentUser = Depends(require_role("admin", "lab_technician", "doctor")),
):
    pool = await get_pool()

    inv = await pool.fetchrow(
        """SELECT li.*, p.full_name AS patient_name, p.date_of_birth, p.gender,
                  hp.full_name AS ordered_by_name
           FROM laboratory_investigation li
           JOIN patient p  ON p.patient_id = li.patient_id
           JOIN healthcare_professional hp ON hp.professional_id = li.ordered_by
           WHERE li.investigation_id = $1""",
        investigation_id,
    )
    if not inv:
        raise HTTPException(404, "Investigation not found")
    if inv["status"] != "Completed":
        raise HTTPException(400, "Investigation not yet completed")

    result = await pool.fetchrow(
        """SELECT lr.*, hp.full_name AS entered_by_name
           FROM lab_result lr
           JOIN healthcare_professional hp ON hp.professional_id = lr.entered_by
           WHERE lr.investigation_id = $1""",
        investigation_id,
    )
    if not result:
        raise HTTPException(400, "No result recorded for this investigation")

    images = await pool.fetch(
        "SELECT image_id, image_data, metadata FROM medical_image WHERE patient_id=$1 AND appointment_id=$2",
        inv["patient_id"], inv["appointment_id"],
    )
    if not images:
        images = await pool.fetch(
            "SELECT image_id, image_data, metadata FROM medical_image WHERE patient_id=$1 ORDER BY uploaded_at DESC LIMIT 3",
            inv["patient_id"],
        )

    ecgs = await pool.fetch(
        "SELECT record_id, record_data, metadata FROM ecg_audio_record WHERE patient_id=$1 AND appointment_id=$2",
        inv["patient_id"], inv["appointment_id"],
    )
    if not ecgs:
        ecgs = await pool.fetch(
            "SELECT record_id, record_data, metadata FROM ecg_audio_record WHERE patient_id=$1 ORDER BY recorded_at DESC LIMIT 1",
            inv["patient_id"],
        )

    tpl = await _get_template(pool)
    ctx = _build_context(dict(inv), dict(result), [dict(r) for r in images], [dict(e) for e in ecgs])
    env = Environment(loader=BaseLoader())
    html = env.from_string(tpl).render(**ctx)
    pdf_bytes = _render_pdf(html)

    meta_json = json.dumps({
        "file_name":       f"lab_report_{investigation_id}.pdf",
        "mime_type":       "application/pdf",
        "file_size_bytes": len(pdf_bytes),
        "generated_at":    datetime.utcnow().isoformat(),
    })
    doc = await pool.fetchrow(
        """INSERT INTO lab_report_document (investigation_id, doc_data, metadata)
           VALUES ($1, $2, $3) RETURNING doc_id""",
        investigation_id, pdf_bytes, meta_json,
    )
    return {"doc_id": doc["doc_id"], "file_name": f"lab_report_{investigation_id}.pdf"}


@router.get("/{doc_id}/data")
async def serve_report(doc_id: int, current_user: CurrentUser = Depends(get_current_user)):
    pool = await get_pool()
    row = await pool.fetchrow(
        "SELECT doc_data, metadata FROM lab_report_document WHERE doc_id = $1", doc_id,
    )
    if not row:
        raise HTTPException(404, "Report not found")
    meta = json.loads(row["metadata"]) if isinstance(row["metadata"], str) else row["metadata"]
    return StreamingResponse(
        io.BytesIO(bytes(row["doc_data"])),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{meta.get("file_name", "report.pdf")}"'},
    )
