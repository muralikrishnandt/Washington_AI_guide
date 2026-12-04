# -*- coding: utf-8 -*-
"""Parse patient bulk-upload sheets with flexible column headings."""

from __future__ import annotations

import csv
import io
import re
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

from form_filler.retell_services import normalize_phone

# Normalized header key → logical field.
_HEADER_ALIASES: Dict[str, str] = {
    # first name
    "firstname": "first_name",
    "first": "first_name",
    "fname": "first_name",
    "givenname": "first_name",
    "given": "first_name",
    "patientfirstname": "first_name",
    "patientfirst": "first_name",
    "memberfirstname": "first_name",
    "clientfirstname": "first_name",
    # last name
    "lastname": "last_name",
    "last": "last_name",
    "lname": "last_name",
    "surname": "last_name",
    "familyname": "last_name",
    "family": "last_name",
    "patientlastname": "last_name",
    "patientlast": "last_name",
    "memberlastname": "last_name",
    "clientlastname": "last_name",
    # full name (split later)
    "name": "full_name",
    "fullname": "full_name",
    "patient": "full_name",
    "patientname": "full_name",
    "membername": "full_name",
    "clientname": "full_name",
    "contactname": "full_name",
    # phone
    "phone": "phone",
    "phonenumber": "phone",
    "phonenr": "phone",
    "mobile": "phone",
    "mobilenumber": "phone",
    "cellphone": "phone",
    "cell": "phone",
    "telephone": "phone",
    "tel": "phone",
    "contact": "phone",
    "contactnumber": "phone",
    "contactphone": "phone",
    "patientphone": "phone",
    "memberphone": "phone",
    "clientphone": "phone",
    # date of birth (required)
    "dob": "date_of_birth",
    "dateofbirth": "date_of_birth",
    "birthdate": "date_of_birth",
    "birthday": "date_of_birth",
    "birth": "date_of_birth",
    "dateborn": "date_of_birth",
    "patientdob": "date_of_birth",
    "patientdateofbirth": "date_of_birth",
    "memberdob": "date_of_birth",
    "clientdob": "date_of_birth",
}


def _normalize_header(raw: Any) -> str:
    text = str(raw or "").strip().lower()
    text = text.replace("&", " and ")
    text = re.sub(r"[^\w\s]", " ", text)
    text = re.sub(r"[\s_\-]+", "", text)
    return text


def _split_full_name(full: str) -> Tuple[str, str]:
    parts = [p for p in re.split(r"\s+", (full or "").strip()) if p]
    if not parts:
        return "", ""
    if len(parts) == 1:
        return parts[0], ""
    return parts[0], " ".join(parts[1:])


def map_headers(headers: List[Any]) -> Dict[str, int]:
    """Map logical fields to column indexes (first match wins)."""
    mapping: Dict[str, int] = {}
    for idx, header in enumerate(headers):
        key = _normalize_header(header)
        if not key:
            continue
        field = _HEADER_ALIASES.get(key)
        if field and field not in mapping:
            mapping[field] = idx
    return mapping


def _cell_value(row: List[Any], idx: Optional[int]) -> Any:
    if idx is None or idx < 0 or idx >= len(row):
        return None
    return row[idx]


def _cell_str(row: List[Any], idx: Optional[int]) -> str:
    value = _cell_value(row, idx)
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _normalize_dob(raw: Any) -> Tuple[str, str]:
    """Return (YYYY-MM-DD, error_code). error_code empty when valid."""
    if raw is None or raw == "":
        return "", "missing_dob"
    if isinstance(raw, datetime):
        return raw.date().isoformat(), ""
    if isinstance(raw, date):
        return raw.isoformat(), ""

    text = str(raw).strip()
    if not text:
        return "", "missing_dob"

    # Excel sometimes serializes dates as float days; openpyxl usually gives datetime.
    if re.fullmatch(r"\d+(\.0+)?", text):
        try:
            from openpyxl.utils.datetime import from_excel

            serial = float(text)
            if 20000 <= serial <= 80000:
                dt = from_excel(serial)
                if isinstance(dt, datetime):
                    return dt.date().isoformat(), ""
                if isinstance(dt, date):
                    return dt.isoformat(), ""
        except Exception:  # noqa: BLE001
            pass

    for fmt in (
        "%Y-%m-%d",
        "%m/%d/%Y",
        "%m-%d-%Y",
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%m/%d/%y",
        "%Y/%m/%d",
        "%b %d %Y",
        "%B %d %Y",
        "%d %b %Y",
        "%d %B %Y",
    ):
        try:
            return datetime.strptime(text, fmt).date().isoformat(), ""
        except ValueError:
            continue

    # Compact YYYYMMDD
    if re.fullmatch(r"\d{8}", text):
        try:
            return datetime.strptime(text, "%Y%m%d").date().isoformat(), ""
        except ValueError:
            pass

    return text, "invalid_dob"


def _row_to_patient(
    row: List[Any], mapping: Dict[str, int], row_number: int
) -> Dict[str, Any]:
    first = _cell_str(row, mapping.get("first_name"))
    last = _cell_str(row, mapping.get("last_name"))
    phone_raw = _cell_str(row, mapping.get("phone"))
    full = _cell_str(row, mapping.get("full_name"))
    dob_raw = _cell_value(row, mapping.get("date_of_birth"))
    dob, dob_err = _normalize_dob(dob_raw)

    if (not first and not last) and full:
        first, last = _split_full_name(full)

    name = f"{first} {last}".replace("  ", " ").strip() or full.strip()
    phone = normalize_phone(phone_raw) if phone_raw else ""

    errors: List[str] = []
    if not first and not name:
        errors.append("missing_first_name")
    if dob_err:
        errors.append(dob_err)
    if not phone_raw:
        errors.append("missing_phone")
    elif not phone or len(re.sub(r"\D", "", phone)) < 10:
        errors.append("invalid_phone")

    return {
        "row": row_number,
        "first_name": first,
        "last_name": last,
        "name": name or first,
        "date_of_birth": dob,
        "phone": phone or phone_raw,
        "phone_raw": phone_raw,
        "ok": not errors,
        "errors": errors,
    }


def _parse_matrix(rows: List[List[Any]]) -> Dict[str, Any]:
    if not rows:
        return {
            "ok": False,
            "error": "The file is empty.",
            "headers_found": [],
            "mapped_fields": {},
            "rows": [],
            "valid_count": 0,
            "invalid_count": 0,
        }

    header_row = rows[0]
    mapping = map_headers(header_row)
    headers_found = [str(h).strip() for h in header_row if str(h or "").strip()]

    if "phone" not in mapping:
        return {
            "ok": False,
            "error": (
                "Could not find a phone column. Use a heading like Phone, "
                "Phone Number, Mobile, or Contact."
            ),
            "headers_found": headers_found,
            "mapped_fields": mapping,
            "rows": [],
            "valid_count": 0,
            "invalid_count": 0,
        }
    if "first_name" not in mapping and "full_name" not in mapping:
        return {
            "ok": False,
            "error": (
                "Could not find a name column. Use First name / First_name, "
                "or a full Name column."
            ),
            "headers_found": headers_found,
            "mapped_fields": mapping,
            "rows": [],
            "valid_count": 0,
            "invalid_count": 0,
        }
    if "date_of_birth" not in mapping:
        return {
            "ok": False,
            "error": (
                "Could not find a date of birth column. Use a heading like "
                "DOB, Date of Birth, or Birth Date."
            ),
            "headers_found": headers_found,
            "mapped_fields": mapping,
            "rows": [],
            "valid_count": 0,
            "invalid_count": 0,
        }

    patients: List[Dict[str, Any]] = []
    for offset, raw in enumerate(rows[1:], start=2):
        if not isinstance(raw, (list, tuple)):
            continue
        cells = list(raw)
        if not any(str(c or "").strip() for c in cells):
            continue
        patients.append(_row_to_patient(cells, mapping, offset))

    valid = sum(1 for p in patients if p["ok"])
    return {
        "ok": True,
        "error": "",
        "headers_found": headers_found,
        "mapped_fields": mapping,
        "rows": patients,
        "valid_count": valid,
        "invalid_count": len(patients) - valid,
        "total": len(patients),
    }


def _read_csv_bytes(data: bytes) -> List[List[Any]]:
    text = None
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        text = data.decode("utf-8", errors="replace")
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",\t|;")
    except csv.Error:
        dialect = csv.excel
    reader = csv.reader(io.StringIO(text), dialect)
    return [list(row) for row in reader]


def _read_xlsx_bytes(data: bytes) -> List[List[Any]]:
    try:
        from openpyxl import load_workbook
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError(
            "openpyxl is required for Excel uploads. Install requirements.txt."
        ) from exc

    wb = load_workbook(filename=io.BytesIO(data), read_only=True, data_only=True)
    try:
        ws = wb.active
        rows: List[List[Any]] = []
        for row in ws.iter_rows(values_only=True):
            rows.append([("" if c is None else c) for c in row])
        return rows
    finally:
        wb.close()


def parse_upload(filename: str, data: bytes) -> Dict[str, Any]:
    """Parse .xlsx / .csv upload into normalized patient rows."""
    name = (filename or "").strip().lower()
    if not data:
        return {
            "ok": False,
            "error": "Empty file.",
            "headers_found": [],
            "mapped_fields": {},
            "rows": [],
            "valid_count": 0,
            "invalid_count": 0,
        }

    try:
        if name.endswith(".csv") or name.endswith(".txt"):
            matrix = _read_csv_bytes(data)
        elif name.endswith(".xlsx") or name.endswith(".xlsm"):
            matrix = _read_xlsx_bytes(data)
        elif name.endswith(".xls"):
            return {
                "ok": False,
                "error": "Old .xls files are not supported. Save as .xlsx or .csv.",
                "headers_found": [],
                "mapped_fields": {},
                "rows": [],
                "valid_count": 0,
                "invalid_count": 0,
            }
        else:
            return {
                "ok": False,
                "error": "Unsupported file type. Upload an .xlsx or .csv file.",
                "headers_found": [],
                "mapped_fields": {},
                "rows": [],
                "valid_count": 0,
                "invalid_count": 0,
            }
    except Exception as exc:  # noqa: BLE001 — surface parse errors to UI
        return {
            "ok": False,
            "error": f"Could not read the file: {exc}",
            "headers_found": [],
            "mapped_fields": {},
            "rows": [],
            "valid_count": 0,
            "invalid_count": 0,
        }

    return _parse_matrix(matrix)
