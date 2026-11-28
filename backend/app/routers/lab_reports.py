import csv as csv_mod
import io
import json
from datetime import datetime

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (
    HRFlowable, Image as RLImage, PageBreak, Paragraph,
    SimpleDocTemplate, Spacer, Table, TableStyle,
)

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from app.auth import CurrentUser, get_current_user, require_role
from app.db import get_pool

router = APIRouter(prefix="/lab-reports", tags=["lab-reports"])

_DARK    = HexColor("#0f172a")
_SLATE   = HexColor("#475569")
_LIGHT   = HexColor("#94a3b8")
_RED     = HexColor("#dc2626")
_GREEN   = HexColor("#16a34a")
_BORDER  = HexColor("#e2e8f0")

PAGE_W = A4[0] - 4 * cm   # usable width at 2cm margins each side


def _build_pdf(inv: dict, result: dict, images: list, ecgs: list) -> bytes:
    styles = getSampleStyleSheet()

    title_s  = ParagraphStyle("tt", parent=styles["Title"],   fontSize=20, spaceAfter=2,  textColor=_DARK, leading=24)
    sub_s    = ParagraphStyle("sb", parent=styles["Normal"],  fontSize=10, spaceAfter=0,  textColor=_SLATE)
    h2_s     = ParagraphStyle("h2", parent=styles["Heading2"],fontSize=11, spaceBefore=18, spaceAfter=8, textColor=_DARK)
    norm     = styles["Normal"]
    small_s  = ParagraphStyle("sm", parent=norm, fontSize=8.5, textColor=_SLATE, spaceAfter=3)
    cap_s    = ParagraphStyle("cp", parent=norm, fontSize=8,   textColor=_LIGHT, spaceAfter=4, alignment=TA_CENTER)
    foot_s   = ParagraphStyle("ft", parent=norm, fontSize=7,   textColor=_LIGHT, alignment=TA_CENTER)
    pg_hd_s  = ParagraphStyle("ph", parent=styles["Title"],   fontSize=16, spaceAfter=6, textColor=_DARK, alignment=TA_CENTER)
    label_s  = ParagraphStyle("lb", parent=norm, fontSize=8,   textColor=_LIGHT, spaceAfter=1)
    meta_s   = ParagraphStyle("mt", parent=norm, fontSize=8,   textColor=_SLATE, spaceAfter=2)

    def _info_table(data):
        t = Table(data, colWidths=[3.5*cm, 7*cm, 3*cm, 3.5*cm])
        t.setStyle(TableStyle([
            ("FONTSIZE",      (0, 0), (-1, -1), 9),
            ("FONTNAME",      (0, 0), (0, -1),  "Helvetica-Bold"),
            ("FONTNAME",      (2, 0), (2, -1),  "Helvetica-Bold"),
            ("TEXTCOLOR",     (0, 0), (0, -1),  _SLATE),
            ("TEXTCOLOR",     (2, 0), (2, -1),  _SLATE),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ("TOPPADDING",    (0, 0), (-1, -1), 3),
        ]))
        return t

    def _footer():
        return [
            Spacer(1, 0.5*cm),
            HRFlowable(width="100%", thickness=0.5, color=_BORDER),
            Paragraph(f'SPCRMS  ·  Generated {datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")}', foot_s),
        ]

    story = []

    # ══════════════════════════════════════════════════════════════════════════
    # PAGE 1 — Details & Result
    # ══════════════════════════════════════════════════════════════════════════
    story.append(Paragraph("SPCRMS Laboratory Report", title_s))
    story.append(Paragraph("Smart Patient &amp; Clinical Record Management System", sub_s))
    story.append(HRFlowable(width="100%", thickness=1.5, color=_DARK, spaceAfter=14))

    story.append(Paragraph("Patient", h2_s))
    story.append(_info_table([
        ["Name",   inv.get("patient_name", ""),       "Gender",     inv.get("gender", "")],
        ["DOB",    str(inv.get("date_of_birth", "")), "Patient ID", str(inv.get("patient_id", ""))],
    ]))

    story.append(Paragraph("Investigation", h2_s))
    story.append(_info_table([
        ["Test",       inv.get("test_name", ""),          "Type",    inv.get("test_type", "")],
        ["Ordered By", inv.get("ordered_by_name", ""),    "Date",    str(inv.get("ordered_at", ""))[:10]],
        ["Status",     inv.get("status", ""),             "Appt #",  str(inv.get("appointment_id", ""))],
    ]))

    story.append(Paragraph("Result", h2_s))

    rv   = result.get("result_value", "")
    unit = (result.get("unit") or "").strip().lstrip("-").strip()
    ref  = result.get("reference_range") or ""
    is_abnormal = result.get("result_status") == "Abnormal"
    status_color = _RED if is_abnormal else _GREEN

    # Result card: colored left-accent bar + light background
    rv_text = f'<b>{rv}</b>' + (f'  <font color="#94a3b8" size="10">{unit}</font>' if unit else "")
    ref_line = Paragraph(f'Reference range:  {ref}', small_s) if ref else Spacer(1, 1)
    status_line = Paragraph(
        f'Status: <b>{result.get("result_status", "")}</b>',
        ParagraphStyle("rs", parent=norm, fontSize=10, textColor=status_color, spaceAfter=2),
    )
    entered_line = Paragraph(
        f'Entered by {result.get("entered_by_name", "")}  ·  {str(result.get("entered_at", ""))[:10]}',
        small_s,
    )
    result_inner = Table(
        [[Paragraph(rv_text, ParagraphStyle("rv", parent=norm, fontSize=12, spaceAfter=6, textColor=_DARK))],
         [ref_line], [status_line], [entered_line]],
        colWidths=[PAGE_W - 0.5*cm],
    )
    result_inner.setStyle(TableStyle([
        ("LEFTPADDING",   (0, 0), (-1, -1), 10),
        ("RIGHTPADDING",  (0, 0), (-1, -1), 8),
        ("TOPPADDING",    (0, 0), (0, 0),   10),
        ("BOTTOMPADDING", (0, -1), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -2), 0),
        ("TOPPADDING",    (0, 1), (-1, -1), 0),
    ]))
    result_card = Table(
        [["", result_inner]],
        colWidths=[0.4*cm, PAGE_W - 0.4*cm],
    )
    result_card.setStyle(TableStyle([
        ("BACKGROUND",    (0, 0), (0, -1),  status_color),
        ("BACKGROUND",    (1, 0), (1, -1),  HexColor("#f8fafc")),
        ("BOX",           (0, 0), (-1, -1), 0.5, _BORDER),
        ("TOPPADDING",    (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
        ("LEFTPADDING",   (0, 0), (0, -1),  0),
        ("RIGHTPADDING",  (0, 0), (0, -1),  0),
        ("LEFTPADDING",   (1, 0), (1, -1),  0),
        ("RIGHTPADDING",  (1, 0), (1, -1),  0),
    ]))
    story.append(result_card)

    # Clinical remarks box — blank space for physician notes
    story.append(Paragraph("Clinical Remarks", h2_s))
    remarks = Table(
        [[""], [""], [""], [""]],
        colWidths=[PAGE_W],
        rowHeights=[1*cm, 1*cm, 1*cm, 1*cm],
    )
    remarks.setStyle(TableStyle([
        ("BOX",           (0, 0), (-1, -1), 0.5, _BORDER),
        ("LINEBELOW",     (0, 0), (-1, -2), 0.3, _BORDER),
        ("BACKGROUND",    (0, 0), (-1, -1), HexColor("#fafafa")),
        ("LEFTPADDING",   (0, 0), (-1, -1), 8),
    ]))
    story.append(remarks)

    # Authorization block at the bottom of page 1
    story.append(Paragraph("Report Authorization", h2_s))
    auth = Table(
        [
            [Paragraph("Ordered By", label_s), "", Paragraph("Result Entered By", label_s), ""],
            [
                Paragraph(f'<b>{inv.get("ordered_by_name", "")}</b>', ParagraphStyle("an", parent=norm, fontSize=10, textColor=_DARK)),
                "",
                Paragraph(f'<b>{result.get("entered_by_name", "")}</b>', ParagraphStyle("an2", parent=norm, fontSize=10, textColor=_DARK)),
                "",
            ],
            [
                Paragraph(f'Date: {str(inv.get("ordered_at", ""))[:10]}', small_s), "",
                Paragraph(f'Date: {str(result.get("entered_at", ""))[:10]}', small_s), "",
            ],
            [
                HRFlowable(width="100%", thickness=0.5, color=_SLATE), "",
                HRFlowable(width="100%", thickness=0.5, color=_SLATE), "",
            ],
            [Paragraph("Signature", label_s), "", Paragraph("Signature", label_s), ""],
        ],
        colWidths=[7*cm, 1*cm, 7*cm, PAGE_W - 15*cm],
    )
    auth.setStyle(TableStyle([
        ("BOX",           (0, 0), (0, -1), 0.5, _BORDER),
        ("BOX",           (2, 0), (2, -1), 0.5, _BORDER),
        ("BACKGROUND",    (0, 0), (0, -1), HexColor("#fafafa")),
        ("BACKGROUND",    (2, 0), (2, -1), HexColor("#fafafa")),
        ("LEFTPADDING",   (0, 0), (-1, -1), 10),
        ("RIGHTPADDING",  (0, 0), (-1, -1), 10),
        ("TOPPADDING",    (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("VALIGN",        (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.append(auth)

    story += _footer()

    # ══════════════════════════════════════════════════════════════════════════
    # PAGE 2 — Medical Images
    # ══════════════════════════════════════════════════════════════════════════
    story.append(PageBreak())
    story.append(Paragraph("Medical Images", pg_hd_s))
    story.append(HRFlowable(width="100%", thickness=1, color=_BORDER, spaceAfter=16))

    if images:
        for img_row in images:
            meta = img_row.get("metadata") or {}
            if isinstance(meta, str):
                meta = json.loads(meta)
            raw = img_row.get("image_data")
            if raw:
                try:
                    rl_img = RLImage(io.BytesIO(bytes(raw)), width=PAGE_W, height=PAGE_W * 1.1, kind="proportional")
                    t = Table([[rl_img]], colWidths=[PAGE_W])
                    t.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER")]))
                    story.append(t)
                    story.append(Spacer(1, 0.3*cm))
                except Exception as exc:
                    story.append(Paragraph(f'[Image unavailable: {exc}]', norm))

            # Metadata table below image
            size_kb = round((meta.get("file_size_bytes") or 0) / 1024, 1)
            img_meta = Table(
                [
                    [
                        Paragraph("Modality", label_s), Paragraph(meta.get("modality", "X-Ray"), meta_s),
                        Paragraph("Body Part", label_s), Paragraph(meta.get("body_part", "—"), meta_s),
                    ],
                    [
                        Paragraph("File", label_s), Paragraph(meta.get("file_name", "—"), meta_s),
                        Paragraph("Size", label_s), Paragraph(f'{size_kb} KB', meta_s),
                    ],
                ],
                colWidths=[2.5*cm, 7*cm, 2.5*cm, PAGE_W - 12*cm],
            )
            img_meta.setStyle(TableStyle([
                ("BACKGROUND",    (0, 0), (-1, -1), HexColor("#f8fafc")),
                ("BOX",           (0, 0), (-1, -1), 0.5, _BORDER),
                ("FONTSIZE",      (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING",    (0, 0), (-1, -1), 4),
                ("LEFTPADDING",   (0, 0), (-1, -1), 8),
            ]))
            story.append(img_meta)
            story.append(Spacer(1, 0.4*cm))
    else:
        story.append(Paragraph("No medical images attached to this investigation.", small_s))

    story += _footer()

    # ══════════════════════════════════════════════════════════════════════════
    # PAGE 3 — ECG
    # ══════════════════════════════════════════════════════════════════════════
    story.append(PageBreak())
    story.append(Paragraph("ECG Recording", pg_hd_s))
    story.append(HRFlowable(width="100%", thickness=1, color=_BORDER, spaceAfter=16))

    if ecgs:
        for ecg_row in ecgs:
            meta = ecg_row.get("metadata") or {}
            if isinstance(meta, str):
                meta = json.loads(meta)
            raw = ecg_row.get("record_data")
            if raw:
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

                    if times:
                        fig, ax = plt.subplots(figsize=(14, 3.5))
                        ax.plot(times, mvs, linewidth=0.7, color="#34d399")
                        ax.set_xlabel("Time (s)", fontsize=9, color="white")
                        ax.set_ylabel("Lead II (mV)", fontsize=9, color="white")
                        ax.set_title(
                            f'Lead II  ·  {meta.get("sample_rate", "")} Hz  ·  {meta.get("duration_sec", "")} s  ·  Source: {meta.get("source", "N/A")}',
                            fontsize=10, color="white", pad=8,
                        )
                        ax.set_facecolor("#0f172a")
                        fig.patch.set_facecolor("#1e293b")
                        ax.tick_params(colors="#94a3b8", labelsize=8)
                        for sp in ax.spines.values():
                            sp.set_color("#334155")
                        ax.grid(True, color="#1e3a5f", linewidth=0.4, alpha=0.6)
                        ecg_buf = io.BytesIO()
                        fig.savefig(ecg_buf, format="png", dpi=130, bbox_inches="tight",
                                    facecolor=fig.get_facecolor())
                        plt.close(fig)
                        ecg_buf.seek(0)
                        story.append(Paragraph(meta.get("original_file", meta.get("file_name", "")), cap_s))
                        story.append(RLImage(ecg_buf, width=PAGE_W, height=PAGE_W * 0.26))
                        story.append(Spacer(1, 0.4*cm))
                except Exception as exc:
                    story.append(Paragraph(f'[ECG chart unavailable: {exc}]', norm))

            leads = meta.get("leads_available")
            leads_str = ", ".join(leads) if isinstance(leads, list) else str(leads or "")
            story.append(Paragraph(
                f'Sample rate: {meta.get("sample_rate", "")} Hz  ·  '
                f'Duration: {meta.get("duration_sec", "")} s  ·  '
                f'Source: {meta.get("source", "N/A")}  ·  '
                f'Leads available: {leads_str}',
                small_s,
            ))
    else:
        story.append(Paragraph("No ECG recordings attached to this investigation.", small_s))

    story += _footer()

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
