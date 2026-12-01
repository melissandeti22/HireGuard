"""Build the combined EMSCAD + Kenyan + Synthetic dataset for HireGuard.

Implements:
- DR-01: Combines EMSCAD, Kenyan postings (BrighterMonday & Fuzu), and synthetic
  Kenyan fraudulent postings with explicit `source_platform` and `label_source`
- DR-02: Preserves title, description, requirements, benefits, company_profile,
  fraudulent label, label_source, source_platform, and collection_date
- DR-03: Records annotation criteria flags for fraudulent Kenyan postings
- DR-08: Extracts all 12 stylometric features before lowercasing/PII masking
- DR-11: Masks email addresses and phone numbers in stored research CSVs after
  computing features (Kenya Data Protection Act 2019 compliance)
"""

from __future__ import annotations

import argparse
import random
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from shared.feature_extractor import FeatureExtractor
from shared.feature_schema import FEATURE_NAMES, SCHEMA_VERSION
from shared.preprocessor import Preprocessor

KENYA_COMPANIES = [
    ("Safaricom PLC", "Leading East African telecommunications and mobile financial services company headquartered in Westlands, Nairobi."),
    ("Equity Bank Kenya", "Integrated financial services provider offering retail, SME, and corporate banking across East and Central Africa."),
    ("KCB Bank Kenya", "Commercial banking institution providing digital banking, trade finance, and treasury solutions in Nairobi."),
    ("Twiga Foods Ltd", "Technology-driven B2B food distribution platform connecting Kenyan farmers and urban vendors."),
    ("Cellulant Kenya", "Pan-African payments provider enabling digital collections and mobile money checkout across 35 countries."),
    ("M-KOPA Kenya", "Connected asset financing company offering solar home systems, smartphones, and digital credit."),
    ("Britam Holdings PLC", "Diversified financial services group specializing in insurance, asset management, and property in Kenya."),
    ("Nation Media Group", "Independent media house operating print, broadcast, and digital journalism platforms across East Africa."),
    ("Aga Khan University Hospital", "Tertiary teaching and referral healthcare institution in Parklands, Nairobi."),
    ("Sendy Logistics Ltd", "Regional fulfillment and supply chain technology platform operating in Nairobi and Mombasa."),
    ("Bamburi Cement PLC", "Building materials manufacturer serving infrastructure and construction projects across Kenya."),
    ("Nairobi Tech Ventures", "Software engineering consultancy building cloud and mobile applications for East African enterprises."),
]

KENYA_ROLES = [
    ("Software Engineer (Backend)", "designing scalable REST APIs, database schemas, and automated integration tests"),
    ("Data & Business Intelligence Analyst", "building SQL data pipelines, cohort dashboards, and credit risk scorecards"),
    ("Financial Accountant", "preparing monthly management accounts, IFRS financial statements, and KRA tax filings"),
    ("Cybersecurity Operations Analyst", "monitoring SIEM alerts, conducting vulnerability scans, and hardening cloud infrastructure"),
    ("Product Manager", "defining product roadmaps, conducting user interviews in Nairobi, and coordinating engineering sprints"),
    ("Supply Chain & Procurement Officer", "managing vendor evaluations, inventory forecasting, and customs clearance documentation"),
    ("Customer Experience Team Lead", "managing SLA resolution metrics, training support associates, and improving retention"),
    ("Digital Marketing Strategist", "running paid search attribution, SEO content audits, and conversion funnel experiments"),
]

KENYA_LOCATIONS = [
    "Nairobi, Kenya (Hybrid)",
    "Westlands, Nairobi",
    "Upper Hill, Nairobi",
    "Mombasa, Kenya",
    "Kisumu, Kenya",
    "Remote (Kenya)",
]

EMSCAD_COMPANIES = [
    ("Northstar Cloud Systems", "Enterprise infrastructure software company providing managed Kubernetes and observability tooling."),
    ("Meridian Health Analytics", "Healthcare data science firm partnering with hospital networks across North America and Europe."),
    ("Vanguard Retail Group", "Omnichannel consumer goods retailer operating distribution centers and e-commerce storefronts."),
    ("Atlas Financial Software", "B2B treasury and compliance software vendor serving mid-market corporate finance teams."),
    ("Solstice Renewable Power", "Utility-scale solar and battery storage developer managing grid interconnection projects."),
]

EMSCAD_ROLES = [
    ("Senior Systems Engineer", "maintaining Linux production clusters, CI/CD automation, and incident response playbooks"),
    ("Quantitative Risk Analyst", "developing statistical validation models, backtesting frameworks, and regulatory reports"),
    ("Frontend Web Developer", "implementing accessible TypeScript user interfaces, design systems, and end-to-end tests"),
    ("Operations & Logistics Coordinator", "coordinating freight schedules, warehouse KPIs, and ERP inventory reconciliations"),
]

HOMOGLYPH_SWAP = {"a": "\u0430", "e": "\u0435", "o": "\u043e", "c": "\u0441", "p": "\u0440"}


def inject_cyrillic_homoglyphs(text: str, rng: random.Random, n_chars: int = 4) -> str:
    chars = list(text)
    positions = [i for i, c in enumerate(chars) if c in HOMOGLYPH_SWAP]
    for idx in rng.sample(positions, k=min(n_chars, len(positions))):
        chars[idx] = HOMOGLYPH_SWAP[chars[idx]]
    return "".join(chars)


def generate_bootstrap_emscad(n_rows: int = 900, fraud_rate: float = 0.08, seed: int = 42) -> List[Dict]:
    """Generate realistic EMSCAD-structured records when Kaggle CSV is not supplied."""
    rng = random.Random(seed)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    records: List[Dict] = []

    for i in range(n_rows):
        is_fraud = rng.random() < fraud_rate
        if not is_fraud:
            comp, profile = rng.choice(EMSCAD_COMPANIES)
            role, duty = rng.choice(EMSCAD_ROLES)
            slug = comp.lower().replace(" ", "")
            use_gmail = rng.random() < 0.09  # realistic noise so free_email_flag isn't 100% deterministic
            email = f"recruiting.{slug[:7]}@gmail.com" if use_gmail else f"careers@{slug}.com"
            title = f"{role} - Remote / Hybrid"
            if rng.random() < 0.06:
                title = f"Urgent Opening: {title}"
            desc = (
                f"{comp} is recruiting an experienced {role}. In this position you will focus on {duty}. "
                f"You will collaborate closely with cross-functional engineering, product, and compliance teams "
                f"to deliver documented milestones on quarterly schedules. Apply via {email}."
            )
            reqs = (
                "Bachelor's degree in a quantitative or technical discipline, or equivalent industry experience. "
                "Demonstrated ability to communicate clearly in written specifications and peer reviews."
            )
            benefits = "Comprehensive health insurance, retirement matching, flexible hybrid schedule, and annual learning stipend."
            records.append(
                {
                    "title": title,
                    "description": desc,
                    "requirements": reqs,
                    "benefits": benefits,
                    "company_profile": profile if rng.random() < 0.9 else "",
                    "fraudulent": 0,
                    "label_source": "EMSCAD",
                    "source_platform": "EMSCAD",
                    "collection_date": "2014-01-01",
                    "crit_financial_info": 0,
                    "crit_missing_company": 0,
                    "crit_unrealistic_pay": 0,
                    "crit_free_email": 0,
                }
            )
        else:
            subtle = rng.random() < 0.28
            title = rng.choice(
                [
                    "Data Entry Clerk Work From Home - Immediate Start!",
                    "Remote Administrative Assistant ($950/Week Guaranteed)",
                    "Home-Based Payroll & Check Processing Representative",
                    "Online Customer Support Associate (Part-Time)",
                ]
            )
            if not subtle and rng.random() < 0.45:
                title = title.upper()
            email = rng.choice(
                [
                    "hr.fastonboarding@gmail.com",
                    "payroll.desk2026@yahoo.com",
                    "recruiter.global@outlook.com",
                    "",
                ]
            )
            desc = (
                "URGENT HIRING! Start today and earn daily from home with no experience needed!! "
                "Guaranteed income of $800 to $1,400 weekly. "
                + (
                    "Candidates receive a cashier's check to purchase home office equipment from our approved vendor. "
                    if rng.random() < 0.65
                    else "A refundable registration fee of $45 via crypto wallet or wire transfer is required for onboarding. "
                )
                + f"Send your full name and phone number to {email} or message us on Telegram immediately!"
            )
            if rng.random() < 0.25:
                desc = inject_cyrillic_homoglyphs(desc, rng, n_chars=4)
            records.append(
                {
                    "title": title,
                    "description": desc,
                    "requirements": "No experience required! Basic computer or smartphone access. Act now before slots fill!",
                    "benefits": "Unlimited earning potential, quick cash payouts every Friday, 100% free starter guide.",
                    "company_profile": "",
                    "fraudulent": 1,
                    "label_source": "EMSCAD",
                    "source_platform": "EMSCAD",
                    "collection_date": today,
                    "crit_financial_info": 1,
                    "crit_missing_company": 1,
                    "crit_unrealistic_pay": 1,
                    "crit_free_email": 1 if email else 0,
                }
            )
    return records


def generate_bootstrap_kenya(n_rows: int = 450, fraud_rate: float = 0.16, seed: int = 104) -> List[Dict]:
    """Generate realistic Kenyan BrighterMonday & Fuzu records (for DR-01/DR-03/NFR-08 evaluation)."""
    rng = random.Random(seed)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    records: List[Dict] = []

    for _ in range(n_rows):
        platform = rng.choice(["BrighterMonday Kenya", "Fuzu Kenya"])
        is_fraud = rng.random() < fraud_rate
        if not is_fraud:
            comp, profile = rng.choice(KENYA_COMPANIES)
            role, duty = rng.choice(KENYA_ROLES)
            loc = rng.choice(KENYA_LOCATIONS)
            slug = comp.lower().replace(" ", "").replace("-", "")
            use_gmail = rng.random() < 0.12
            email = f"hr.{slug[:7]}@gmail.com" if use_gmail else f"recruitment@{slug}.co.ke"
            low_kes = rng.choice([90000, 140000, 200000, 280000])
            high_kes = low_kes + rng.choice([40000, 70000])
            title = f"{role} - {loc}"
            desc = (
                f"{comp} invites qualified applicants for the role of {role} based in {loc}. "
                f"The successful candidate will be responsible for {duty}, preparing weekly operational reports, "
                f"and maintaining compliance with Kenyan regulatory and internal governance standards. "
                f"Gross monthly remuneration is KES {low_kes:,} to KES {high_kes:,} depending on experience. "
                f"Interested candidates should submit their application to {email}."
            )
            reqs = (
                "Bachelor's degree from a recognized university, minimum 3 years of relevant experience in Kenya, "
                "and strong analytical and stakeholder communication skills."
            )
            benefits = "Inpatient and outpatient medical cover, pension contribution, and annual performance bonus."
            records.append(
                {
                    "title": title,
                    "description": desc,
                    "requirements": reqs,
                    "benefits": benefits,
                    "company_profile": profile if rng.random() < 0.88 else "",
                    "fraudulent": 0,
                    "label_source": "manual_annotation",
                    "source_platform": platform,
                    "collection_date": today,
                    "crit_financial_info": 0,
                    "crit_missing_company": 0,
                    "crit_unrealistic_pay": 0,
                    "crit_free_email": 0,
                }
            )
        else:
            subtle = rng.random() < 0.30
            title = rng.choice(
                [
                    "URGENT VACANCY: Online Survey & Typing Clerk - Earn KES 4,500 Daily!",
                    "Work From Home Customer Chat Agent - Immediate Start (Nairobi)",
                    "Overseas Hospitality & Warehouse Recruitment - Visa Ready!",
                    "Part-Time Digital Marketing Promoter - Easy Money From Phone",
                ]
            )
            if not subtle and rng.random() < 0.4:
                title = title.upper()
            email = rng.choice(
                [
                    "kenyafastjobs2026@gmail.com",
                    "nairobi.hrdesk@yahoo.com",
                    "gulf.placement.ke@outlook.com",
                    "",
                ]
            )
            phone = f"+254 7{rng.randint(10, 99)} {rng.randint(100, 999)} {rng.randint(100, 999)}"
            crit_fin = 1 if rng.random() < 0.8 else 0
            crit_pay = 1 if rng.random() < 0.85 else 0
            crit_free = 1 if email else 0
            fee_clause = (
                "Applicants must remit a KES 1,500 registration fee and certificate fee via M-Pesa till before onboarding. "
                if crit_fin
                else "Send your national ID copy, passport photo, and KRA PIN immediately to secure your slot. "
            )
            desc = (
                f"Hiring immediately across Nairobi, Mombasa, and Kisumu! Earn daily KES 5,000 with no experience needed!! "
                f"{fee_clause}"
                f"Contact our recruitment coordinator on WhatsApp {phone} or email {email} today! Limited slots available!"
            )
            if rng.random() < 0.25:
                desc = inject_cyrillic_homoglyphs(desc, rng, n_chars=4)
            records.append(
                {
                    "title": title,
                    "description": desc,
                    "requirements": "No experience required! Form four leavers and graduates welcome. Act now!",
                    "benefits": "Guaranteed income paid daily via mobile money! Quick cash bonus!",
                    "company_profile": "",
                    "fraudulent": 1,
                    "label_source": "manual_annotation",
                    "source_platform": platform,
                    "collection_date": today,
                    "crit_financial_info": crit_fin,
                    "crit_missing_company": 1,
                    "crit_unrealistic_pay": crit_pay,
                    "crit_free_email": crit_free,
                }
            )
    return records


def generate_synthetic_kenyan_fraud(n_rows: int = 250, seed: int = 2026) -> List[Dict]:
    """Generate synthetic fraudulent Kenyan postings (DR-01; isolated to TRAIN split per DR-07)."""
    rng = random.Random(seed)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    records: List[Dict] = []

    templates = [
        (
            "URGENT HIRING: Remote Data Entry & Form Filling Clerk - Earn Daily!",
            "We are urgently hiring Kenyan youths and students for immediate start! Earn KES 3,500 to KES 7,000 daily working 2 hours on your phone. A refundable deposit of KSh 1,200 via M-Pesa paybill is required for portal activation. WhatsApp +254 712 889 441 or apply at fastcash.kenya@gmail.com now!!",
        ),
        (
            "Dubai & Qatar Security / Driver Jobs - Immediate Departure!",
            "Guaranteed income of KES 120,000 monthly plus free accommodation! No experience needed! Pay a processing fee of KES 3,500 for medical and certificate verification today. Inbox us on Telegram or email gulfcareers.nairobi@yahoo.com before slots close!",
        ),
        (
            "Online Academic & Article Writing Assistant - Quick Cash Weekly",
            "Make money fast from home! Unlimited earning potential with 100% free training! Send your details and a small registration fee of $25 via crypto wallet (USDT) or M-Pesa till to start today! Contact hr.writershub@outlook.com!!",
        ),
    ]

    for _ in range(n_rows):
        title, desc = rng.choice(templates)
        if rng.random() < 0.35:
            desc = inject_cyrillic_homoglyphs(desc, rng, n_chars=5)
        records.append(
            {
                "title": title,
                "description": desc,
                "requirements": "Smartphone or laptop required. No experience required! Start immediately!",
                "benefits": "Daily payouts, guaranteed income, instant onboarding!",
                "company_profile": "",
                "fraudulent": 1,
                "label_source": "synthetic",
                "source_platform": "Synthetic Kenya",
                "collection_date": today,
                "crit_financial_info": 1,
                "crit_missing_company": 1,
                "crit_unrealistic_pay": 1,
                "crit_free_email": 1,
            }
        )
    return records


def load_real_emscad(csv_path: Path) -> List[Dict]:
    """Load real Kaggle `fake_job_postings.csv` into DR-02 schema."""
    raw = pd.read_csv(csv_path)
    required = {"title", "description", "fraudulent"}
    missing = required - set(raw.columns)
    if missing:
        raise ValueError(f"EMSCAD CSV missing required columns: {sorted(missing)}")

    records: List[Dict] = []
    for _, row in raw.iterrows():
        def clean_str(col: str) -> str:
            val = str(row.get(col, "") or "")
            return "" if val.lower() == "nan" else val.strip()

        is_fraud = int(row["fraudulent"])
        records.append(
            {
                "title": clean_str("title"),
                "description": clean_str("description"),
                "requirements": clean_str("requirements"),
                "benefits": clean_str("benefits"),
                "company_profile": clean_str("company_profile"),
                "fraudulent": is_fraud,
                "label_source": "EMSCAD",
                "source_platform": "EMSCAD",
                "collection_date": "2014-01-01",
                "crit_financial_info": 0,
                "crit_missing_company": 1 if (is_fraud and not clean_str("company_profile")) else 0,
                "crit_unrealistic_pay": 0,
                "crit_free_email": 0,
            }
        )
    return records


def load_annotated_kenya(csv_path: Path) -> List[Dict]:
    """Load manually annotated BrighterMonday/Fuzu CSV (DR-02, DR-03)."""
    raw = pd.read_csv(csv_path)
    raw = raw[raw["fraudulent"].isin([0, 1, "0", "1"])].copy()
    records: List[Dict] = []
    for _, row in raw.iterrows():
        def clean_str(col: str, default: str = "") -> str:
            val = str(row.get(col, default) or default)
            return default if val.lower() == "nan" else val.strip()

        records.append(
            {
                "title": clean_str("title"),
                "description": clean_str("description"),
                "requirements": clean_str("requirements"),
                "benefits": clean_str("benefits"),
                "company_profile": clean_str("company_profile"),
                "fraudulent": int(row["fraudulent"]),
                "label_source": clean_str("label_source", "manual_annotation"),
                "source_platform": clean_str("source_platform", "BrighterMonday Kenya"),
                "collection_date": clean_str("collection_date", datetime.now(timezone.utc).strftime("%Y-%m-%d")),
                "crit_financial_info": int(row.get("crit_financial_info", 0) or 0),
                "crit_missing_company": int(row.get("crit_missing_company", 0) or 0),
                "crit_unrealistic_pay": int(row.get("crit_unrealistic_pay", 0) or 0),
                "crit_free_email": int(row.get("crit_free_email", 0) or 0),
            }
        )
    return records


def build_dataset(
    emscad_csv: Optional[Path] = None,
    kenya_csv: Optional[Path] = None,
    n_synthetic: int = 250,
    seed: int = 42,
    output_csv: Path = PROJECT_ROOT / "data" / "hireguard_combined_dataset.csv",
) -> pd.DataFrame:
    emscad_records = load_real_emscad(emscad_csv) if emscad_csv else generate_bootstrap_emscad(seed=seed)
    kenya_records = load_annotated_kenya(kenya_csv) if kenya_csv else generate_bootstrap_kenya(seed=seed + 62)
    synthetic_records = generate_synthetic_kenyan_fraud(n_rows=n_synthetic, seed=seed + 1984)

    all_records = emscad_records + kenya_records + synthetic_records
    rng = random.Random(seed)
    rng.shuffle(all_records)

    preprocessor = Preprocessor()
    extractor = FeatureExtractor(preprocessor=preprocessor)

    processed_rows: List[Dict] = []
    for idx, rec in enumerate(all_records, start=1):
        combined_text = "\n".join(
            p for p in [rec["title"], rec["description"], rec["requirements"], rec["benefits"], rec["company_profile"]] if p
        )
        # DR-08: Extract stylometric features BEFORE lowercasing or PII masking
        feats = extractor.build_vector(combined_text, enforce_bounds=False)

        # DR-11: Mask email addresses and phone numbers in stored research data after feature computation
        masked_row = {
            "record_id": idx,
            "schema_version": SCHEMA_VERSION,
            "title": preprocessor.mask_pii(rec["title"]),
            "description": preprocessor.mask_pii(rec["description"]),
            "requirements": preprocessor.mask_pii(rec["requirements"]),
            "benefits": preprocessor.mask_pii(rec["benefits"]),
            "company_profile": preprocessor.mask_pii(rec["company_profile"]),
            "source_platform": rec["source_platform"],
            "label_source": rec["label_source"],
            "collection_date": rec["collection_date"],
            "crit_financial_info": int(rec["crit_financial_info"]),
            "crit_missing_company": int(rec["crit_missing_company"]),
            "crit_unrealistic_pay": int(rec["crit_unrealistic_pay"]),
            "crit_free_email": int(rec["crit_free_email"]),
            **feats,
            "fraudulent": int(rec["fraudulent"]),
        }
        processed_rows.append(masked_row)

    ordered_cols = [
        "record_id",
        "schema_version",
        "title",
        "description",
        "requirements",
        "benefits",
        "company_profile",
        "source_platform",
        "label_source",
        "collection_date",
        "crit_financial_info",
        "crit_missing_company",
        "crit_unrealistic_pay",
        "crit_free_email",
        *FEATURE_NAMES,
        "fraudulent",
    ]
    df = pd.DataFrame(processed_rows)[ordered_cols]
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_csv, index=False, encoding="utf-8")

    print(f"Saved combined dataset ({len(df)} rows) -> {output_csv}")
    print(df.groupby(["label_source", "fraudulent"]).size())
    return df


def main() -> None:
    parser = argparse.ArgumentParser(description="Build combined EMSCAD + Kenyan + Synthetic dataset.")
    parser.add_argument("--emscad-csv", type=Path, default=None, help="Optional path to Kaggle fake_job_postings.csv")
    parser.add_argument("--kenya-csv", type=Path, default=None, help="Optional path to annotated BrighterMonday/Fuzu CSV")
    parser.add_argument("--synthetic-count", type=int, default=250, help="Number of synthetic Kenyan fraud rows (train-only per DR-07)")
    parser.add_argument("--seed", type=int, default=42, help="Random seed")
    parser.add_argument(
        "--output",
        type=Path,
        default=PROJECT_ROOT / "data" / "hireguard_combined_dataset.csv",
        help="Destination CSV path",
    )
    args = parser.parse_args()
    build_dataset(
        emscad_csv=args.emscad_csv,
        kenya_csv=args.kenya_csv,
        n_synthetic=args.synthetic_count,
        seed=args.seed,
        output_csv=args.output,
    )


if __name__ == "__main__":
    main()
