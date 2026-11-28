#!/usr/bin/env python3
"""
Probe PDF generation locally.

Usage:
    export DATABASE_URL="postgresql://user:pass@host/dbname"
    cd backend
    python -I ../db/probe_report.py [investigation_id] [output.pdf]

Defaults: investigation_id=1, output=probe_report.pdf
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

import asyncpg
from jinja2 import Environment, BaseLoader
from app.routers.lab_reports import DEFAULT_TEMPLATE, _build_context, _render_pdf


async def main():
    inv_id   = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    out_path = sys.argv[2] if len(sys.argv) > 2 else "probe_report.pdf"

    db_url = os.environ.get("DATABASE_URL")
    if not db_url:
        print("ERROR: DATABASE_URL not set")
        sys.exit(1)

    conn = await asyncpg.connect(db_url)

    inv = await conn.fetchrow(
        """SELECT li.*, p.full_name AS patient_name, p.date_of_birth, p.gender,
                  hp.full_name AS ordered_by_name
           FROM laboratory_investigation li
           JOIN patient p  ON p.patient_id = li.patient_id
           JOIN healthcare_professional hp ON hp.professional_id = li.ordered_by
           WHERE li.investigation_id = $1""",
        inv_id,
    )
    if not inv:
        print(f"ERROR: investigation {inv_id} not found")
        await conn.close(); sys.exit(1)

    print(f"Investigation: {inv['test_name']}  status={inv['status']}  patient={inv['patient_name']}")

    result = await conn.fetchrow(
        """SELECT lr.*, hp.full_name AS entered_by_name
           FROM lab_result lr
           JOIN healthcare_professional hp ON hp.professional_id = lr.entered_by
           WHERE lr.investigation_id = $1""",
        inv_id,
    )
    if not result:
        print("ERROR: no result recorded")
        await conn.close(); sys.exit(1)

    print(f"Result:  {result['result_value']} {result['unit'] or ''}  ({result['result_status']})")

    images = await conn.fetch(
        "SELECT image_id, image_data, metadata FROM medical_image WHERE patient_id=$1 AND appointment_id=$2",
        inv["patient_id"], inv["appointment_id"],
    )
    if not images:
        images = await conn.fetch(
            "SELECT image_id, image_data, metadata FROM medical_image WHERE patient_id=$1 ORDER BY uploaded_at DESC LIMIT 3",
            inv["patient_id"],
        )

    ecgs = await conn.fetch(
        "SELECT record_id, record_data, metadata FROM ecg_audio_record WHERE patient_id=$1 AND appointment_id=$2",
        inv["patient_id"], inv["appointment_id"],
    )
    if not ecgs:
        ecgs = await conn.fetch(
            "SELECT record_id, record_data, metadata FROM ecg_audio_record WHERE patient_id=$1 ORDER BY recorded_at DESC LIMIT 1",
            inv["patient_id"],
        )

    print(f"Images: {len(images)}  ECGs: {len(ecgs)}")

    # try template from DB, fall back to DEFAULT_TEMPLATE
    tpl_row = await conn.fetchrow(
        "SELECT html_content FROM report_template WHERE is_active = TRUE ORDER BY template_id DESC LIMIT 1"
    )
    tpl = (tpl_row["html_content"]
           if tpl_row and tpl_row["html_content"] != "__PENDING_PYTHON_SEED__"
           else DEFAULT_TEMPLATE)

    await conn.close()

    print("Building context…")
    ctx = _build_context(dict(inv), dict(result), [dict(r) for r in images], [dict(e) for e in ecgs])

    print("Rendering HTML…")
    env = Environment(loader=BaseLoader())
    html = env.from_string(tpl).render(**ctx)

    print("Converting to PDF…")
    pdf = _render_pdf(html)

    with open(out_path, "wb") as f:
        f.write(pdf)

    print(f"Saved {len(pdf):,} bytes → {out_path}")


asyncio.run(main())
