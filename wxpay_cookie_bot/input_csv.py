from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class MerchantRecord:
    company_name: str
    merchant_id: str
    row_number: int


_COMPANY_KEYS = ("company_name", "merchant_name", "MERCHANT_NAME")
_MERCHANT_ID_KEYS = ("merchant_id", "MERCHANT_ID")


def _normalize_header(header: str) -> str:
    return header.strip().lower()


def _pick_key(fieldnames: list[str], candidates: tuple[str, ...]) -> str | None:
    normalized = {_normalize_header(name): name for name in fieldnames}
    for candidate in candidates:
        normalized_candidate = _normalize_header(candidate)
        if normalized_candidate in normalized:
            return normalized[normalized_candidate]
    return None


def read_merchants_csv(csv_path: Path) -> list[MerchantRecord]:
    csv_path = Path(csv_path)
    if not csv_path.exists():
        raise FileNotFoundError(str(csv_path))

    last_error: Exception | None = None
    for encoding in ("utf-8-sig", "utf-8", "gbk"):
        try:
            with csv_path.open("r", encoding=encoding, newline="") as fp:
                reader = csv.DictReader(fp)
                if not reader.fieldnames:
                    raise ValueError("CSV has no header row.")

                company_key = _pick_key(reader.fieldnames, _COMPANY_KEYS)
                merchant_id_key = _pick_key(reader.fieldnames, _MERCHANT_ID_KEYS)
                if not company_key or not merchant_id_key:
                    raise ValueError(
                        "CSV missing required columns. Need company_name/merchant_name and merchant_id."
                    )

                records: list[MerchantRecord] = []
                for index, row in enumerate(reader, start=2):  # header is line 1
                    company_raw = (row.get(company_key) or "").strip()
                    merchant_id_raw = (row.get(merchant_id_key) or "").strip()
                    if not company_raw and not merchant_id_raw:
                        continue
                    if not company_raw or not merchant_id_raw:
                        raise ValueError(
                            f"Row {index}: missing company_name or merchant_id."
                        )
                    records.append(
                        MerchantRecord(
                            company_name=company_raw,
                            merchant_id=str(merchant_id_raw),
                            row_number=index,
                        )
                    )
                return records
        except Exception as exc:  # try next encoding
            last_error = exc

    raise RuntimeError(f"Failed to read CSV with supported encodings: {csv_path}") from last_error

