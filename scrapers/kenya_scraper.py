"""Ethical, robots.txt-compliant scraper for BrighterMonday Kenya & Fuzu Kenya.

Implements:
- Section 3.2.1 & 3.8.2: BeautifulSoup + Requests HTML parsing
- DR-02: Captures title, description, requirements, benefits, company_profile,
  source_platform, and collection_date
- DR-03: Outputs annotation criteria columns for manual labeling
- DR-10: Checks robots.txt and enforces polite rate limiting
- IR-08: Bounded exponential-backoff retries; skips and logs layout mismatches
"""

from __future__ import annotations

import argparse
import logging
import random
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import pandas as pd
import requests
from bs4 import BeautifulSoup

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("hireguard.scraper")

DEFAULT_HEADERS = {
    "User-Agent": "HireGuardAcademicResearchBot/1.0 (Strathmore University BSc ICS Research; contact: research@strathmore.edu)",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-KE,en;q=0.9",
}

FUZU_CATEGORY_URLS = [
    "https://www.fuzu.com/kenya/jobs",
    "https://www.fuzu.com/kenya/jobs/sales-marketing",
    "https://www.fuzu.com/kenya/jobs/administration-office",
    "https://www.fuzu.com/kenya/jobs/customer-service",
    "https://www.fuzu.com/kenya/jobs/accounting-finance",
    "https://www.fuzu.com/kenya/jobs/it-software",
    "https://www.fuzu.com/kenya/jobs/hospitality-tourism",
]


@dataclass
class ScrapedPosting:
    title: str
    description: str
    requirements: str
    benefits: str
    company_profile: str
    source_platform: str
    label_source: str
    collection_date: str
    source_url: str
    # DR-03 manual annotation fields (populated by human annotator after scraping)
    fraudulent: str = ""
    crit_financial_info: int = 0
    crit_missing_company: int = 0
    crit_unrealistic_pay: int = 0
    crit_free_email: int = 0


class KenyaJobScraper:
    """Rate-limited, robots-aware scraper for Kenyan recruitment boards."""

    def __init__(
        self,
        min_delay: float = 2.5,
        max_delay: float = 4.5,
        max_retries: int = 3,
        timeout: int = 15,
    ) -> None:
        self.min_delay = min_delay
        self.max_delay = max_delay
        self.max_retries = max_retries
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)
        self._robots_cache: Dict[str, RobotFileParser] = {}

    def is_allowed(self, url: str) -> bool:
        """Check robots.txt permission before fetching any URL (DR-10)."""
        parsed = urlparse(url)
        base = f"{parsed.scheme}://{parsed.netloc}"
        if base not in self._robots_cache:
            rp = RobotFileParser()
            robots_url = urljoin(base, "/robots.txt")
            try:
                resp = self.session.get(robots_url, timeout=self.timeout)
                if resp.status_code == 200:
                    rp.parse(resp.text.splitlines())
                else:
                    rp.allow_all = True
            except Exception as exc:
                logger.warning("Could not fetch %s (%s); defaulting to cautious allow.", robots_url, exc)
                rp.allow_all = True
            self._robots_cache[base] = rp

        allowed = self._robots_cache[base].can_fetch(DEFAULT_HEADERS["User-Agent"], url)
        if not allowed:
            logger.warning("Blocked by robots.txt (DR-10): %s", url)
        return allowed

    def fetch_with_retry(self, url: str) -> Optional[str]:
        """Fetch page HTML with bounded retries and exponential backoff (IR-08)."""
        if not self.is_allowed(url):
            return None

        for attempt in range(1, self.max_retries + 1):
            try:
                time.sleep(random.uniform(self.min_delay, self.max_delay))
                resp = self.session.get(url, timeout=self.timeout)
                if resp.status_code == 200:
                    return resp.text
                if resp.status_code in {429, 500, 502, 503, 504}:
                    wait = (2 ** attempt) + random.uniform(0.5, 1.5)
                    logger.warning(
                        "HTTP %s for %s (attempt %d/%d); backing off %.1fs",
                        resp.status_code,
                        url,
                        attempt,
                        self.max_retries,
                        wait,
                    )
                    time.sleep(wait)
                else:
                    logger.error("Non-retriable HTTP %s for %s; skipping.", resp.status_code, url)
                    return None
            except requests.RequestException as exc:
                wait = (2 ** attempt) + random.uniform(0.5, 1.5)
                logger.warning(
                    "Request error for %s (%s) on attempt %d/%d; retrying in %.1fs",
                    url,
                    exc,
                    attempt,
                    self.max_retries,
                    wait,
                )
                time.sleep(wait)

        logger.error("Exhausted %d retries for %s; skipping.", self.max_retries, url)
        return None

    def parse_brightermonday_listing(self, html_text: str, url: str) -> Optional[ScrapedPosting]:
        """Parse a BrighterMonday Kenya job detail page; log & skip unexpected layouts (IR-08)."""
        soup = BeautifulSoup(html_text, "html.parser")
        title_el = soup.find(["h1", "h2"])
        if not title_el or not title_el.get_text(strip=True):
            logger.warning("Unexpected BrighterMonday layout (missing title) at %s; skipping.", url)
            return None

        title = title_el.get_text(" ", strip=True)
        main_blocks = soup.select("article, .job-description, [data-cy='job-description'], section")
        body_text = "\n".join(
            blk.get_text("\n", strip=True) for blk in main_blocks if len(blk.get_text(strip=True)) > 80
        )
        if len(body_text) < 60:
            logger.warning("Unexpected BrighterMonday layout (insufficient body text) at %s; skipping.", url)
            return None

        company_el = soup.select_one("[data-cy='company-name'], .company-name, a[href*='/company/']")
        company_profile = company_el.get_text(" ", strip=True) if company_el else ""

        return ScrapedPosting(
            title=title,
            description=body_text[:12000],
            requirements="",
            benefits="",
            company_profile=company_profile,
            source_platform="BrighterMonday Kenya",
            label_source="manual_annotation",
            collection_date=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            source_url=url,
        )

    def parse_fuzu_listing(self, html_text: str, url: str) -> Optional[ScrapedPosting]:
        """Parse a Fuzu Kenya job detail page; log & skip unexpected layouts (IR-08)."""
        soup = BeautifulSoup(html_text, "html.parser")
        title_el = soup.find("h1")
        if not title_el or not title_el.get_text(strip=True):
            logger.warning("Unexpected Fuzu layout (missing title) at %s; skipping.", url)
            return None

        title = title_el.get_text(" ", strip=True)
        paragraphs = [
            p.get_text(" ", strip=True)
            for p in soup.select("main p, main li, .job-details p, .job-details li")
            if len(p.get_text(strip=True)) > 15
        ]
        body_text = "\n".join(paragraphs)
        if len(body_text) < 60:
            logger.warning("Unexpected Fuzu layout (insufficient body text) at %s; skipping.", url)
            return None

        company_el = soup.select_one("a[href*='/company/'], .employer-name")
        company_profile = company_el.get_text(" ", strip=True) if company_el else ""

        return ScrapedPosting(
            title=title,
            description=body_text[:12000],
            requirements="",
            benefits="",
            company_profile=company_profile,
            source_platform="Fuzu Kenya",
            label_source="manual_annotation",
            collection_date=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            source_url=url,
        )

    def scrape_platform(
        self,
        platform: str,
        start_page: int = 1,
        end_page: int = 5,
        known_urls: Optional[set[str]] = None,
    ) -> List[ScrapedPosting]:
        """Discover and parse public job detail pages for BrighterMonday or Fuzu Kenya."""
        platform_key = platform.strip().lower()
        known = known_urls or set()
        discovered_urls: List[str] = []

        if platform_key == "brightermonday":
            index_base = "https://www.brightermonday.co.ke/jobs"
            link_filter = "/listings/"
            parser_fn = self.parse_brightermonday_listing
            index_urls = [f"{index_base}?page={page}" for page in range(start_page, end_page + 1)]
        elif platform_key == "fuzu":
            index_base = "https://www.fuzu.com/kenya/jobs"
            link_filter = "/kenya/jobs/"
            parser_fn = self.parse_fuzu_listing
            index_urls = FUZU_CATEGORY_URLS
        else:
            raise ValueError("Platform must be 'brightermonday' or 'fuzu'.")

        for page_url in index_urls:
            html_text = self.fetch_with_retry(page_url)
            if not html_text:
                continue
            soup = BeautifulSoup(html_text, "html.parser")
            for a_tag in soup.find_all("a", href=True):
                full_url = urljoin(index_base, a_tag["href"]).split("#")[0]
                if (
                    link_filter in full_url
                    and full_url not in FUZU_CATEGORY_URLS
                    and full_url != index_base
                    and full_url not in discovered_urls
                    and full_url not in known
                ):
                    discovered_urls.append(full_url)

        logger.info("Discovered %d new candidate URLs on %s", len(discovered_urls), platform)
        results: List[ScrapedPosting] = []
        for job_url in discovered_urls:
            detail_html = self.fetch_with_retry(job_url)
            if not detail_html:
                continue
            record = parser_fn(detail_html, job_url)
            if record:
                results.append(record)
        return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Scrape public Kenyan job postings for annotation (DR-02/DR-03).")
    parser.add_argument(
        "--platform",
        choices=["brightermonday", "fuzu", "both"],
        default="both",
        help="Target Kenyan recruitment platform.",
    )
    parser.add_argument("--start-page", type=int, default=1, help="First BrighterMonday index page to scrape.")
    parser.add_argument("--end-page", type=int, default=5, help="Last BrighterMonday index page to scrape.")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/kenya_scraped_unlabeled.csv"),
        help="Destination CSV path for manual annotation (appends & deduplicates if file exists).",
    )
    args = parser.parse_args()

    existing_df = pd.read_csv(args.output) if args.output.exists() else pd.DataFrame()
    known_urls = set(existing_df["source_url"].dropna().astype(str)) if "source_url" in existing_df.columns else set()

    scraper = KenyaJobScraper()
    platforms = ["brightermonday", "fuzu"] if args.platform == "both" else [args.platform]
    all_records: List[ScrapedPosting] = []
    for plat in platforms:
        all_records.extend(
            scraper.scrape_platform(
                plat,
                start_page=args.start_page,
                end_page=args.end_page,
                known_urls=known_urls,
            )
        )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    new_df = pd.DataFrame([asdict(r) for r in all_records])
    if not existing_df.empty and not new_df.empty:
        df = pd.concat([existing_df, new_df], ignore_index=True).drop_duplicates(subset=["source_url"])
    elif not new_df.empty:
        df = new_df
        
    else:
        df = existing_df

    df.to_csv(args.output, index=False, encoding="utf-8")
    logger.info("Total rows in %s: %d (+%d new)", args.output, len(df), len(df) - len(existing_df))


if __name__ == "__main__":
    main()