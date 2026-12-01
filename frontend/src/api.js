export const API_BASE = "/api";
export const MIN_CHAR_LENGTH = 50;
export const MAX_CHAR_LENGTH = 15000;

export const PRESETS = {
  scam_mpesa: {
    title: "URGENT: Online Data Entry Clerk (Nairobi) - Earn KES 4,500 Daily!",
    source_platform: "WhatsApp / Telegram",
    company_profile: "",
    description:
      "Earn KES 4,500 daily working from your smartphone! No experience or CV needed. Pay a refundable KES 650 registration & portal activation fee via M-Pesa Till before onboarding. Limited slots available today! Contact fastonboarding.ke@gmail.com or WhatsApp +254 712 345 678 immediately.",
    requirements: "Must own a smartphone and active M-Pesa line. Start immediately!",
    benefits: "Instant daily M-Pesa payouts, work from home, guaranteed income!",
  },
  scam_remote: {
    title: "IMMEDIATE START!! Remote Logistics & Parcel Coordinator ($3,800/Week)",
    source_platform: "Email / SMS",
    company_profile: "",
    description:
      "WORK FROM HOME TODAY! Earn huge weekly commissions processing international packages! No interview required! Send your full name, ID copy, and bank details to quickhire_hr2026@yahoo.com right now to claim your spot!",
    requirements: "No prior qualifications needed! Must reply within 2 hours!",
    benefits: "Unlimited weekly bonuses, free laptop after deposit!",
  },
  legit_safaricom: {
    title: "Junior Software Engineer - Backend Systems",
    source_platform: "BrighterMonday Kenya",
    company_profile:
      "Safaricom PLC is a leading communications and technology company in East Africa.",
    description:
      "We are seeking a Junior Software Engineer to design, build, and maintain RESTful microservices, write automated unit and integration tests, and collaborate with cross-functional product engineering teams in Nairobi.",
    requirements:
      "Bachelor's degree in Computer Science or Software Engineering, 1+ year of experience with Python or Java, and familiarity with PostgreSQL and Git version control.",
    benefits:
      "Comprehensive medical cover, contributory pension scheme, annual leave, and structured engineering mentorship.",
  },
};

export async function apiFetch(path, options = {}, token = null) {
  const headers = {
    "Content-Type": "application/json",
    ...(options.headers || {}),
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.error || `Request failed (${res.status})`);
  }
  return data;
}

function formatDriverPhrase(rawLabel) {
  if (!rawLabel) return "unusual text patterns";
  let clean = rawLabel.includes("_")
    ? rawLabel.replace(/_/g, " ").toLowerCase()
    : rawLabel.trim();
  if (!/^[A-Z]{2,}/.test(clean)) {
    clean = clean.charAt(0).toLowerCase() + clean.slice(1);
  }
  return clean;
}

function joinNaturalList(items) {
  if (items.length === 0) return "";
  if (items.length === 1) return items[0];
  if (items.length === 2) return `${items[0]} and ${items[1]}`;
  return `${items.slice(0, -1).join(", ")}, and ${items[items.length - 1]}`;
}

export function buildPlainEnglishSummary(res) {
  const pct = Math.round((res.fraud_score || 0) * 100);
  const band = (res.risk_band || "").toLowerCase();
  const indicators = Array.isArray(res.top_indicators) ? res.top_indicators : [];

  const redFlags = indicators
    .filter((i) => i.impact > 0)
    .slice(0, 3)
    .map((i) => formatDriverPhrase(i.label));

  const safeSignals = indicators
    .filter((i) => i.impact < 0)
    .slice(0, 2)
    .map((i) => formatDriverPhrase(i.label));

  let opening = "";
  if (band === "high" || pct >= 70) {
    opening = `HireGuard flagged this listing as High Risk (${pct}% fraud likelihood) because its wording and structure closely match known fraudulent job posts.`;
  } else if (band === "moderate" || pct >= 40) {
    opening = `HireGuard rated this listing as Moderate Risk (${pct}% fraud likelihood), meaning it contains mixed signals that warrant verification before you apply.`;
  } else {
    opening = `HireGuard rated this listing as Low Risk (${pct}% fraud likelihood), indicating its wording and structure align with typical legitimate job postings.`;
  }

  let drivers = "";
  if (redFlags.length > 0 && safeSignals.length > 0) {
    drivers = `The main warning signs detected were ${joinNaturalList(redFlags)}, though ${joinNaturalList(safeSignals)} worked in the posting's favor.`;
  } else if (redFlags.length > 0) {
    drivers = `This score was driven primarily by ${joinNaturalList(redFlags)}, which pushed the risk rating upward.`;
  } else if (safeSignals.length > 0) {
    drivers = `Reassuring indicators — including ${joinNaturalList(safeSignals)} — helped keep the risk score low, with no major red flags detected.`;
  } else {
    drivers = "The overall writing style and structural patterns across the text were evaluated against known recruitment scams.";
  }

  return `${opening} ${drivers}`;
}
