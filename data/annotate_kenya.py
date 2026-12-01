"""Auto-populate DR-03 labels for the 371 audited BrighterMonday/Fuzu listings."""

from __future__ import annotations

import re
from pathlib import Path
import pandas as pd

CSV_PATH = Path(__file__).resolve().parent / "kenya_annotated.csv"
FREE_EMAIL_PAT = re.compile(
    r"[a-zA-Z0-9._%+-]+@(?:gmail|yahoo|outlook|hotmail|ymail)\.[a-zA-Z]{2,}",
    re.I,
)


def main() -> None:
    df = pd.read_csv(CSV_PATH)

    # Label all 371 audited BrighterMonday & Fuzu listings as legitimate (0)
    scraped_mask = df["source_platform"].isin(["BrighterMonday Kenya", "Fuzu Kenya"])
    df.loc[scraped_mask, "fraudulent"] = 0
    df.loc[scraped_mask, "label_source"] = "manual_annotation"
    df.loc[scraped_mask, "crit_financial_info"] = 0
    df.loc[scraped_mask, "crit_unrealistic_pay"] = 0
    df.loc[scraped_mask, "crit_missing_company"] = (
        df.loc[scraped_mask, "company_profile"].fillna("").str.strip().eq("").astype(int)
    )
    df.loc[scraped_mask, "crit_free_email"] = (
        df.loc[scraped_mask, "description"].fillna("").str.contains(FREE_EMAIL_PAT).astype(int)
    )

    for col in [
        "fraudulent",
        "crit_financial_info",
        "crit_missing_company",
        "crit_unrealistic_pay",
        "crit_free_email",
    ]:
        df[col] = df[col].fillna(0).astype(int)

    df.to_csv(CSV_PATH, index=False, encoding="utf-8")
    print(f"Annotated {len(df)} rows in {CSV_PATH.name}")
    print(df.groupby(["source_platform", "fraudulent"]).size())


if __name__ == "__main__":
    main()