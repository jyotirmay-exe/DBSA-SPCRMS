import csv as csv_mod
import io
import json
from datetime import datetime

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (
    HRFlowable, Image as RLImage, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from app.auth import CurrentUser, get_current_user, require_role
from app.db import get_pool

router = APIRouter(prefix="/lab-reports", tags=["lab-reports"])

_SLATE = HexColor("#475569")
_RED   = HexColor("#dc2626")
_GREEN = HexColor("#16a34a")


def _build_pdf(inv: dict, result: dict, images: list, ecgs: list) -> bytes:
    styles = getSampleStyleSheet()

    title_s  = ParagraphStyle("t",  parent=styles["Title"],    fontSize=18, spaceAfter=4,  textColor=HexColor("#0f172a"))
    sub_s    = ParagraphStyle("s",  parent=styles["Normal"],   fontSize=10, textColor=_SLATE)
    h2_s     = ParagraphStyle("h2", parent=styles["Heading2"], fontSize=12, textColor=HexColor("#0f172a"), spaceBefore=14, spaceAfter=4)
    normal   = styles["Normal"]
    small_s  = ParagraphStyle("sm", parent=normal, fontSize=8,  textColor=_SLATE)
    cap_s    = ParagraphStyle("cp", parent=normal, fontSize=8,  textColor=_SLATE)
    foot_s   = ParagraphStyle("ft", parent=normal, fontSize=7,  textColor=_SLATE, alignment=TA_CENTER)

    def _tbl(data, col_widths):
        t = Table(data, colWidths=col_widths)
        t.setStyle(TableStyle([
            ("FONTSIZE",    (0, 0), (-1, -1), 9),
            ("FONTNAME",    (0, 0), (0, -1),  "Helvetica-Bold"),
            ("FONTNAME",    (2, 0), (2, -1),  "Helvetica-Bold"),
            ("TEXTCOLOR",   (0, 0), (0, -1),  _SLATE),
            ("TEXTCOLOR",   (2, 0), (2, -1),  _SLATE),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        return t

    story = []

    # ── Header ────────────────────────────────────────────────────────────────
    story.append(Paragraph("SPCRMS Laboratory Report", title_s))
    story.append(Paragraph("Smart Patient & Clinical Record Management System", sub_s))
    story.append(HRFlowable(width="100%", thickness=1, color=_SLATE, spaceAfter=10))

    # ── Patient ───────────────────────────────────────────────────────────────
    story.append(Paragraph("Patient Details", h2_s))
    story.append(_tbl([
        ["Patient",    inv.get("patient_name", ""),        "Gender",     inv.get("gender", "")],
        ["DOB",        str(inv.get("date_of_birth", "")),  "Patient ID", str(inv.get("patient_id", ""))],
    ], [3*cm, 7*cm, 3*cm, 4*cm]))

    # ── Investigation ─────────────────────────────────────────────────────────
    story.append(Paragraph("Investigation", h2_s))
    story.append(_tbl([
        ["Test",       inv.get("test_name", ""),           "Type",    inv.get("test_type", "")],
        ["Ordered By", inv.get("ordered_by_name", ""),     "Date",    str(inv.get("ordered_at", ""))[:10]],
        ["Status",     inv.get("status", ""),              "Appt #",  str(inv.get("appointment_id", ""))],
    ], [3*cm, 7*cm, 3*cm, 4*cm]))

    # ── Result ────────────────────────────────────────────────────────────────
    story.append(Paragraph("Result", h2_s))
    rv = result.get("result_value", "")
    unit = result.get("unit") or ""
    story.append(Paragraph(
        f'<b>{rv}</b>{"  <font color=\"#64748b\">" + unit + "</font>" if unit else ""}',
        ParagraphStyle("rv", parent=normal, fontSize=14),
    ))
    if result.get("reference_range"):
        story.append(Paragraph(f'Reference: {result["reference_range"]}', small_s))
    status_color = _RED if result.get("result_status") == "Abnormal" else _GREEN
    story.append(Paragraph(
        f'Status: <b>{result.get("result_status", "")}</b>',
        ParagraphStyle("rs", parent=normal, fontSize=10, textColor=status_color),
    ))
    story.append(Paragraph(
        f'Entered by: {result.get("entered_by_name", "")}  ·  {str(result.get("entered_at", ""))[:10]}',
        small_s,
    ))

    # ── Medical Images ────────────────────────────────────────────────────────
    if images:
        story.append(Paragraph("Medical Images", h2_s))
        for img_row in images:
            meta = img_row.get("metadata") or {}
            if isinstance(meta, str):
                meta = json.loads(meta)
            raw = img_row.get("image_data")
            if raw:
                try:
                    rl_img = RLImage(io.BytesIO(bytes(raw)), width=12*cm, height=9*cm, kind="proportional")
                    story.append(Paragraph(meta.get("file_name", "X-Ray"), cap_s))
                    story.append(rl_img)
                    story.append(Spacer(1, 0.3*cm))
                except Exception:
                    story.append(Paragraph(f'[Image: {meta.get("file_name", "unavailable")}]', normal))

    # ── ECG ───────────────────────────────────────────────────────────────────
    if ecgs:
        story.append(Paragraph("ECG Recording", h2_s))
        for ecg_row in ecgs:
            meta = ecg_row.get("metadata") or {}
            if isinstance(meta, str):
                meta = json.loads(meta)
            raw = ecg_row.get("record_data")
            if raw:
                try:
                    times, mvs = [], []
                    reader = csv_mod.reader(bytes(raw).decode("utf-8").splitlines())
                    for i, row_v in enumerate(reader):
                        if i == 0:
                            continue
                        if len(row_v) >= 2:
                            try:
                                times.append(float(row_v[0]) / 1000)
                                mvs.append(float(row_v[1]))
                            except ValueError:
                                continue

                    if times:
                        fig, ax = plt.subplots(figsize=(12, 2.5))
                        ax.plot(times, mvs, linewidth=0.6, color="#34d399")
                        ax.set_xlabel("Time (s)", fontsize=8, color="white")
                        ax.set_ylabel("Lead II (mV)", fontsize=8, color="white")
                        ax.set_title(
                            f'ECG Lead II  ·  {meta.get("sample_rate", "")} Hz  ·  {meta.get("duration_sec", "")}s',
                            fontsize=9, color="white",
                        )
                        ax.set_facecolor("#0f172a")
                        fig.patch.set_facecolor("#1e293b")
                        ax.tick_params(colors="white", labelsize=7)
                        for spine in ax.spines.values():
                            spine.set_color("#475569")
                        ecg_buf = io.BytesIO()
                        fig.savefig(ecg_buf, format="png", dpi=120, bbox_inches="tight",
                                    facecolor=fig.get_facecolor())
                        plt.close(fig)
                        ecg_buf.seek(0)
                        story.append(Paragraph(meta.get("original_file", meta.get("file_name", "ECG")), cap_s))
                        story.append(RLImage(ecg_buf, width=15*cm, height=3.8*cm))
                        story.append(Spacer(1, 0.2*cm))
                except Exception as exc:
                    story.append(Paragraph(f'[ECG chart unavailable: {exc}]', normal))

            leads = meta.get("leads_available")
            leads_str = ", ".join(leads) if isinstance(leads, list) else str(leads or "")
            story.append(Paragraph(
                f'Source: {meta.get("source", "N/A")}  ·  '
                f'{meta.get("sample_rate", "")} Hz  ·  '
                f'{meta.get("duration_sec", "")}s  ·  '
                f'Leads: {leads_str}',
                ParagraphStyle("ecgm", parent=normal, fontSize=7, textColor=_SLATE),
            ))

    # ── Footer ────────────────────────────────────────────────────────────────
    story.append(Spacer(1, 1*cm))
    story.append(HRFlowable(width="100%", thickness=0.5, color=_SLATE))
    story.append(Paragraph(
        f'Generated by SPCRMS  ·  {datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")}',
        foot_s,
    ))

    buf = io.BytesIO()
    SimpleDocTemplate(
        buf, pagesize=A4,
        rightMargin=2*cm, leftMargin=2*cm, topMargin=2*cm, bottomMargin=2*cm,
    ).build(story)
    return buf.getvalue()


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

    # media linked to this appointment first, fall back to all patient media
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

    pdf_bytes = _build_pdf(
        dict(inv), dict(result),
        [dict(r) for r in images],
        [dict(e) for e in ecgs],
    )

    meta_json = json.dumps({
        "file_name": f"lab_report_{investigation_id}.pdf",
        "mime_type": "application/pdf",
        "file_size_bytes": len(pdf_bytes),
        "generated_at": datetime.utcnow().isoformat(),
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
