"""Pre-clean scraped BrighterMonday & Fuzu postings in data/kenya_annotated.csv."""

from __future__ import annotations

import re
from pathlib import Path
import pandas as pd

DATA_DIR = Path(__file__).resolve().parent
CSV_PATH = DATA_DIR / "kenya_annotated.csv"

FREE_EMAIL_PAT = re.compile(
    r"[a-zA-Z0-9._%+-]+@(?:gmail|yahoo|outlook|hotmail|ymail)\.[a-zA-Z]{2,}",
    re.I,
)


def clean_record(row: pd.Series) -> pd.Series:
    desc = str(row["description"] or "")
    title = str(row["title"] or "").strip()
    comp = str(row["company_profile"] or "").strip()
    if comp.lower() == "nan" or len(comp) <= 1:
        comp = ""

    if row["source_platform"] == "BrighterMonday Kenya":
        lines = [ln.strip() for ln in desc.splitlines() if ln.strip()]
        header_lines = lines[: lines.index("Share link")] if "Share link" in lines else lines[:25]
        title_indices = [i for i, ln in enumerate(header_lines) if ln.lower() == title.lower()]
        if not comp and title_indices and title_indices[-1] + 1 < len(header_lines):
            candidate = header_lines[title_indices[-1] + 1]
            if candidate.lower() not in {"anonymous employer", "confidential", "easy apply"}:
                comp = candidate

        body_match = re.search(
            r"Job summary\s*(.*?)\s*(?:Log In and Apply|Important safety tips|Report Job)",
            desc,
            re.S,
        )
        if body_match:
            desc = body_match.group(1).strip()
    else:
        desc = re.split(r"\nSelected articles on cover letters|\nGet Interviews: 5 Steps", desc)[0].strip()
        if not comp:
            for ln in desc.splitlines():
                if " | " in ln and any(k in ln.lower() for k in ("full-time", "part-time", "contract")):
                    comp = ln.split("|")[0].strip()
                    break

    has_free_email = 1 if FREE_EMAIL_PAT.search(desc) else 0
    missing_comp = 1 if not comp else 0
    return pd.Series([desc, comp, missing_comp, has_free_email])


def main() -> None:
    if not CSV_PATH.exists():
        raise FileNotFoundError(f"Could not find {CSV_PATH}")

    df = pd.read_csv(CSV_PATH)
    # Drop the non-job supplier Request for Quotation (Row 224)
    df = df[~df["title"].str.startswith("Request for Quotation", na=False)].reset_index(drop=True)

    df[["description", "company_profile", "crit_missing_company", "crit_free_email"]] = df.apply(
        clean_record, axis=1
    )
    df.to_csv(CSV_PATH, index=False, encoding="utf-8")

    print(
        f"Cleaned {len(df)} rows in {CSV_PATH.name} | "
        f"Companies extracted: {(df['company_profile'] != '').sum()} | "
        f"Free email flags: {int(df['crit_free_email'].sum())}"
    )


if __name__ == "__main__":
    main()