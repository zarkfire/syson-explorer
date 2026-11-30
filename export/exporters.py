"""Exports CSV, Excel et JSON (bytes, prets pour st.download_button)."""
from __future__ import annotations

import io
import json
import zipfile
from typing import Any

import pandas as pd

_LABELS = {"parts": "Parts", "ports": "Ports", "connectors": "Connecteurs",
           "exchanges": "Echanges", "packages": "Packages"}


def _flat(v: Any) -> Any:
    if v is None or isinstance(v, (str, int, float, bool)):
        return v
    if isinstance(v, (list, tuple, set)):
        return "; ".join(str(_flat(x)) for x in v)
    if isinstance(v, dict):
        return json.dumps(v, ensure_ascii=False)
    return str(v)


def to_frame(rows: list[dict]) -> pd.DataFrame:
    return pd.DataFrame([{k: _flat(v) for k, v in r.items()} for r in rows])


def to_csv(rows: list[dict]) -> bytes:
    """UTF-8 avec BOM : s'ouvre correctement dans Excel."""
    return to_frame(rows).to_csv(index=False).encode("utf-8-sig")


def to_csv_zip(data: dict[str, list[dict]]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, rows in data.items():
            z.writestr(f"{name}.csv", to_csv(rows))
    return buf.getvalue()


def to_json(payload: dict) -> bytes:
    return json.dumps(payload, indent=2, ensure_ascii=False, default=str).encode("utf-8")


def to_excel(payload: dict) -> bytes:
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    buf = io.BytesIO()
    meta = payload["metadata"]
    meta_rows = [{"cle": k, "valeur": json.dumps(v, ensure_ascii=False) if isinstance(v, dict) else v}
                 for k, v in meta.items()]
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        pd.DataFrame(meta_rows).to_excel(xw, sheet_name="Metadonnees", index=False)
        for name, rows in payload["data"].items():
            df = to_frame(rows) if rows else pd.DataFrame({"info": ["aucune donnee"]})
            df.to_excel(xw, sheet_name=_LABELS.get(name, name)[:31], index=False)
        head_fill = PatternFill("solid", fgColor="DCE6F5")
        for ws in xw.book.worksheets:
            for c in ws[1]:
                c.font, c.fill = Font(bold=True), head_fill
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
            for i, col in enumerate(ws.columns, 1):
                width = max((len(str(c.value)) for c in col if c.value is not None), default=8)
                ws.column_dimensions[get_column_letter(i)].width = min(max(width + 2, 10), 60)
    return buf.getvalue()
