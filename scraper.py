"""
scraper.py — SEEK Job Scraper (Category-Based, High Quality)

RESPONSIBILITY:
- Scrape jobs from SEEK category URL
- NO filtering logic
- NO eligibility logic
- NO ranking logic

All intelligence happens downstream.
"""

import asyncio
import hashlib
import random
from playwright.async_api import async_playwright

# ─────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────

SEARCH_URLS = [
    "https://www.seek.com.au/analyst-jobs/in-All-Australia/full-time?daterange=3"
]

MAX_JOBS = 40  # increased since we now use a single strong source

DELAY_MIN = 2.0
DELAY_MAX = 4.5

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:123.0) Gecko/20100101 Firefox/123.0",
]

# ─────────────────────────────────────────────
# UTILITIES
# ─────────────────────────────────────────────

def make_job_id(url: str) -> str:
    return hashlib.md5(url.encode()).hexdigest()[:12]


# ─────────────────────────────────────────────
# DESCRIPTION SCRAPER
# ─────────────────────────────────────────────

async def scrape_job_description(page, url: str) -> str:
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=25000)
        await asyncio.sleep(random.uniform(1.5, 3.0))

        selectors = [
            "[data-automation='jobAdDetails']",
            "[data-testid='job-detail-body']",
            "article",
            "main",
        ]

        for selector in selectors:
            try:
                el = await page.query_selector(selector)
                if el:
                    text = await el.inner_text()
                    if text and len(text) > 200:
                        return text.strip()[:6000]
            except Exception:
                continue

        return await page.evaluate("() => document.body.innerText")[:6000]

    except Exception as e:
        print(f"  ✗ Description fetch error: {e}")
        return ""


# ─────────────────────────────────────────────
# SCRAPER CORE
# ─────────────────────────────────────────────

async def scrape_seek_url(url: str, seen_urls: set) -> list:
    jobs = []

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)

        context = await browser.new_context(
            user_agent=random.choice(USER_AGENTS),
            viewport={"width": 1366, "height": 768},
            locale="en-AU",
        )

        page = await context.new_page()

        try:
            print(f"\nSearching URL:")
            print(url)

            await page.goto(url, wait_until="domcontentloaded", timeout=30000)
            await asyncio.sleep(random.uniform(3, 5))

            job_cards = await page.query_selector_all("[data-automation='normalJob']")
            print(f"  Found {len(job_cards)} job cards")

            for card in job_cards[:MAX_JOBS]:
                try:
                    # ── TITLE ─────────────────────────────
                    title_el = await card.query_selector("h3 a, h2 a")
                    title = (await title_el.inner_text()).strip() if title_el else ""
                    if not title:
                        continue

                    # ── URL ───────────────────────────────
                    link_el = await card.query_selector("a[href*='/job/']")
                    if not link_el:
                        continue

                    href = await link_el.get_attribute("href")
                    if not href:
                        continue

                    job_url = (
                        f"https://www.seek.com.au{href}"
                        if href.startswith("/")
                        else href
                    )

                    # ── DEDUP ─────────────────────────────
                    if job_url in seen_urls:
                        continue
                    seen_urls.add(job_url)

                    # ── METADATA ──────────────────────────
                    company_el = await card.query_selector("[class*='company']")
                    loc_el = await card.query_selector("[class*='location']")
                    salary_el = await card.query_selector("[class*='salary']")

                    company = (await company_el.inner_text()).strip() if company_el else ""
                    location = (await loc_el.inner_text()).strip() if loc_el else ""
                    salary = (await salary_el.inner_text()).strip() if salary_el else ""

                    # ── DESCRIPTION ───────────────────────
                    detail_page = await context.new_page()
                    description = await scrape_job_description(detail_page, job_url)
                    await detail_page.close()

                    if not description:
                        continue

                    job_id = make_job_id(job_url)

                    jobs.append({
                        "job_id": job_id,
                        "title": title,
                        "company": company,
                        "location": location,
                        "salary": salary,
                        "description": description,
                        "url": job_url,
                        "source": "seek_analyst_category"
                    })

                    print(f"  ✓ Scraped: {title} | {company}")

                    await asyncio.sleep(random.uniform(DELAY_MIN, DELAY_MAX))

                except Exception as e:
                    print(f"  ✗ Card error: {e}")
                    continue

        except Exception as e:
            print(f"  ✗ Page error: {e}")

        finally:
            await browser.close()

    return jobs


# ─────────────────────────────────────────────
# MAIN RUNNER
# ─────────────────────────────────────────────

async def run_scraper() -> int:
    from database import save_job, get_job_count_today

    if get_job_count_today() >= 80:
        print("Daily limit reached.")
        return 0

    seen_urls = set()
    total_saved = 0

    for url in SEARCH_URLS:
        try:
            jobs = await scrape_seek_url(url, seen_urls)

            for job in jobs:
                if save_job(job):
                    total_saved += 1

            await asyncio.sleep(random.uniform(5, 10))

        except Exception as e:
            print(f"Scrape failed: {e}")

    print(f"\nScraping complete. {total_saved} jobs saved.")
    return total_saved


def scrape_now() -> int:
    return asyncio.run(run_scraper())


if __name__ == "__main__":
    print(scrape_now())