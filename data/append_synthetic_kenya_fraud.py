"""Generate and append 60 realistic Kenyan fraudulent postings to data/kenya_annotated.csv."""

from __future__ import annotations

import argparse
import random
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd

CSV_PATH = Path(__file__).resolve().parent / "kenya_annotated.csv"

COLUMNS = [
    "title",
    "description",
    "requirements",
    "benefits",
    "company_profile",
    "source_platform",
    "label_source",
    "collection_date",
    "source_url",
    "fraudulent",
    "crit_financial_info",
    "crit_missing_company",
    "crit_unrealistic_pay",
    "crit_free_email",
]


def build_kenyan_scam_rows(
    n_rows: int = 60,
    seed: int = 20261129,
    label_source: str = "synthetic",
) -> pd.DataFrame:
    rng = random.Random(seed)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    towns = ["Nairobi", "Westlands, Nairobi", "Mombasa", "Kisumu", "Nakuru", "Eldoret", "Thika", "Kiambu"]
    prefixes = ["712", "724", "741", "758", "792", "113"]
    free_domains = ["gmail.com", "yahoo.com", "outlook.com"]

    rows = []
    for i in range(n_rows):
        town = rng.choice(towns)
        phone = f"+254 {rng.choice(prefixes)} {rng.randint(100, 999)} {rng.randint(100, 999)}"
        domain = rng.choice(free_domains)
        archetype = i % 6

        if archetype == 0:
            # 1. WhatsApp / SMS daily-pay micro-task & data-entry lure
            daily = rng.choice(["KES 3,500", "KES 4,500", "KES 5,000", "KES 6,500"])
            fee = rng.choice(["KES 450", "KES 650", "KES 800", "KES 1,200"])
            title = rng.choice([
                f"URGENT: Online Data Entry & WhatsApp Survey Clerk ({town}) - Earn {daily} Daily!",
                f"Part-Time Smartphone Typing & Form Processing Agent - {daily}/Day Guaranteed",
                f"Work From Home Digital Task Associate ({town}) - Immediate Payouts!",
            ])
            email = f"fastonboarding.ke{10 + i}@{domain}"
            desc = (
                f"We are urgently onboarding youths, students, and jobseekers in {town} for remote data entry and "
                f"online brand survey tasks. Earn {daily} daily working 2 hours from your smartphone with no prior "
                f"experience needed. To activate your task portal and receive your starter login, pay a refundable "
                f"KYC & registration fee of {fee} via M-Pesa Till before onboarding. "
                f"Send 'READY' on WhatsApp {phone} or email {email} immediately before slots fill!"
            )
            reqs = "Smartphone or laptop with internet bundle. No experience required. Immediate start."
            benefits = f"Guaranteed daily M-Pesa payouts ({daily}/day) plus weekly airtime bonus."
            company = ""
            crit_fin, crit_miss, crit_pay, crit_email = 1, 1, 1, 1

        elif archetype == 1:
            # 2. Rogue Gulf / Middle East overseas recruitment agency (unverified / upfront fees)
            gulf_city = rng.choice(["Dubai, UAE", "Doha, Qatar", "Riyadh, Saudi Arabia", "Abu Dhabi, UAE"])
            gulf_role = rng.choice([
                "Warehouse & Packaging Helper",
                "Corporate Security Guard & Driver",
                "Hotel Housekeeping & Kitchen Steward",
                "Supermarket Cashier & Store Assistant",
            ])
            fee = rng.choice(["KES 18,500", "KES 25,000", "KES 35,000", "KES 45,000"])
            email = f"gulfplacements.nairobi{i}@{domain}"
            title = f"{gulf_role} – {gulf_city} (Urgent Visa Ready Intake from {town})"
            desc = (
                f"Direct international placement for {gulf_role} positions in {gulf_city}. Guaranteed tax-free salary "
                f"of KES 135,000 monthly plus free accommodation, meals, and flight ticket. No prior overseas experience "
                f"required. Shortlisted candidates must submit a scanned passport copy, National ID, and remit {fee} "
                f"via M-Pesa Paybill for mandatory medical fitness testing and visa attestation within 48 hours. "
                f"Contact our recruitment desk via WhatsApp {phone} or send documents to {email}."
            )
            reqs = "Valid Kenyan passport or waiting card, KCSE certificate, and readiness to travel within 2 weeks."
            benefits = "KES 135,000 monthly salary, free housing, transport, and medical cover."
            company = rng.choice(["Al-Noor Global Manpower Consultants", "Horizon Gulf Career Links Ltd", ""])
            crit_fin, crit_miss, crit_pay, crit_email = 1, (0 if company else 1), 1, 1

        elif archetype == 2:
            # 3. Fake County / NGO / Public-Service enumerator & calling-letter intake
            org = rng.choice([
                "Kenya Community Resilience & Relief Initiative",
                "Nairobi Metropolitan Youth Empowerment Program",
                "East Africa Rural Agribusiness & Food Survey",
                "National Civic Data & Logistics Support Desk",
            ])
            fee = rng.choice(["KES 1,000", "KES 1,500", "KES 2,000"])
            email = f"hr.intake.programs{i}@{domain}"
            title = f"Field Data Enumerator & County Mobilization Assistant ({town})"
            desc = (
                f"{org} is recruiting 45 temporary field enumerators and ward mobilization clerks across {town}. "
                f"Selected candidates receive a guaranteed monthly allowance of KES 68,000 with immediate deployment. "
                f"Because slots are limited, shortlisted applicants must forward their National ID copy, KRA PIN "
                f"certificate, and a refundable uniform and clearance verification fee of {fee} via M-Pesa prior to "
                f"receiving their official calling letter. Submit applications to {email} or WhatsApp {phone}."
            )
            reqs = "KCSE mean grade C- and above or college diploma. Android smartphone for field reporting."
            benefits = "KES 68,000 monthly stipend, daily field lunch allowance, and completion certificate."
            company = org if i % 2 == 0 else ""
            crit_fin, crit_miss, crit_pay, crit_email = 1, (0 if company else 1), 1, 1

        elif archetype == 3:
            # 4. Subtle corporate-mimic remote admin/billing clerk (calm formal prose, NO ALL-CAPS)
            comp = rng.choice([
                "Meridian Back-Office & Logistics Solutions",
                "Vanguard Remote Operations Partners",
                "Crestline Digital Commerce Support Ltd",
                "Sterling Regional Administrative Services",
            ])
            role = rng.choice([
                "Remote Administrative & Billing Coordinator",
                "Home-Based Quality Assurance & Order Verification Clerk",
                "Junior Remote Accounts & Payroll Assistant",
                "Virtual Client Onboarding & Dispatch Associate",
            ])
            email = f"onboarding.{comp.split()[0].lower()}{i}@{domain}"
            title = f"{role} – Remote ({town})"
            desc = (
                f"{comp} is expanding its East African remote support team and invites applications for the role of "
                f"{role}. You will verify vendor invoices, update daily dispatch logs, and process client payout "
                f"schedules from home. Successful applicants receive guaranteed weekly compensation of KES 28,000 "
                f"with full remote training provided and no prior industry experience necessary. To finalize your "
                f"staff profile, send your CV, bank account or M-Pesa settlement details, and a refundable software "
                f"token deposit of KES 2,500 to {email}."
            )
            reqs = "Diploma or degree in any field, reliable home internet, and strong written communication skills."
            benefits = "Weekly direct settlement, flexible remote hours, and performance bonuses."
            company = comp
            crit_fin, crit_miss, crit_pay, crit_email = 1, 0, 1, 1

        elif archetype == 4:
            # 5. Unsolicited instant-offer / identity-harvesting lure (steals ID/KRA PIN/M-Pesa statement)
            title = rng.choice([
                f"Immediate Placement: Customer Verification & SIM Registration Officer ({town})",
                f"Direct Hiring: Back-Office Loan Processing & KYC Clerk – {town}",
                f"Urgent Intake: Supermarket & Warehouse Stock Takers ({town}) - Start Tomorrow",
            ])
            email = f"recruitment.desk.ke{i}@{domain}"
            desc = (
                f"No interview required—candidates who apply today start orientation tomorrow in {town}! "
                f"Earn KES 55,000 monthly basic pay plus weekly allowances. To generate your staff badge and payroll "
                f"file immediately, email clear scans of your National ID (front and back), KRA PIN certificate, "
                f"NSSF/SHA numbers, and active M-Pesa statement to {email} or message {phone} on WhatsApp within 3 hours."
            )
            reqs = "Kenyan citizen aged 18 to 40 years. No prior experience needed."
            benefits = "Immediate onboarding, KES 55,000 monthly pay, and transport allowance."
            company = ""
            crit_fin, crit_miss, crit_pay, crit_email = 1, 1, 0, 1

        else:
            # 6. High-retainer sales / merchandising trap requiring mandatory paid "starter kit"
            fee = rng.choice(["KES 1,800", "KES 2,500", "KES 3,200"])
            email = f"agency.promotions{i}@{domain}"
            title = f"Brand Ambassador & FMCG Field Promoter ({town}) – KES 75,000 Retainer"
            desc = (
                f"Fast-growing distribution agency hiring 30 Brand Ambassadors in {town}. Guaranteed monthly retainer "
                f"of KES 75,000 plus daily commissions with zero prior sales experience required. Applicants must "
                f"purchase the mandatory branded promotional starter kit and training manual at {fee} via M-Pesa "
                f"before reporting for deployment. Contact {phone} or send your details to {email} today."
            )
            reqs = "Energetic team player, good communication skills, aged 19–35."
            benefits = "KES 75,000 guaranteed retainer, daily commission, and branded merchandise."
            company = ""
            crit_fin, crit_miss, crit_pay, crit_email = 1, 1, 1, 1

        rows.append(
            {
                "title": title,
                "description": desc,
                "requirements": reqs,
                "benefits": benefits,
                "company_profile": company,
                "source_platform": "Synthetic Kenya",
                "label_source": label_source,
                "collection_date": today,
                "source_url": f"synthetic://kenya-scam-{i + 1:03d}",
                "fraudulent": 1,
                "crit_financial_info": crit_fin,
                "crit_missing_company": crit_miss,
                "crit_unrealistic_pay": crit_pay,
                "crit_free_email": crit_email,
            }
        )

    return pd.DataFrame(rows)[COLUMNS]


def main() -> None:
    parser = argparse.ArgumentParser(description="Append synthetic Kenyan scam rows to kenya_annotated.csv.")
    parser.add_argument("--count", type=int, default=60, help="Number of synthetic scam rows to append")
    parser.add_argument(
        "--label-source",
        choices=["synthetic", "manual_annotation"],
        default="synthetic",
        help="Use 'synthetic' for train-only isolation (DR-07), or 'manual_annotation' for end-to-end eval testing",
    )
    args = parser.parse_args()

    existing = pd.read_csv(CSV_PATH)
    # Remove any prior synthetic rows so re-running is idempotent
    existing = existing[~existing["source_url"].fillna("").str.startswith("synthetic://")].reset_index(drop=True)

    new_scams = build_kenyan_scam_rows(n_rows=args.count, label_source=args.label_source)
    combined = pd.concat([existing, new_scams], ignore_index=True)
    combined.to_csv(CSV_PATH, index=False, encoding="utf-8")

    print(f"Updated {CSV_PATH.name}: {len(combined)} total rows")
    print(combined.groupby(["label_source", "fraudulent"]).size())


if __name__ == "__main__":
    main()