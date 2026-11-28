"""
convert_ecg_wfdb.py — convert PhysioNet WFDB record to upload-ready CSV.

Usage:
  python db/convert_ecg_wfdb.py /Users/I578446/Documents/00001_lr

Output: ecg_physionet.csv in current directory. Upload via app as ECG for any patient.

Requires: wfdb  (pip install wfdb)
"""

import csv
import sys

try:
    import wfdb
except ImportError:
    sys.exit("Install wfdb: pip install wfdb")

record_path = sys.argv[1] if len(sys.argv) > 1 else "/Users/I578446/Documents/00001_lr"
out_path = "ecg_physionet.csv"

rec = wfdb.rdrecord(record_path)

# pick Lead II (index 1)
lead_index = rec.sig_name.index("II") if "II" in rec.sig_name else 1
lead2 = rec.p_signal[:, lead_index]
interval_ms = 1000.0 / rec.fs

with open(out_path, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["time_ms", "lead_II_mV"])
    for i, v in enumerate(lead2):
        w.writerow([round(i * interval_ms, 2), round(float(v), 4)])

print(f"Written: {out_path} ({rec.sig_len} samples, {rec.sig_len / rec.fs:.1f}s @ {rec.fs}Hz)")
print(f"Upload this file via Upload ECG in the app.")
