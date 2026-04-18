"""
scheduler.py — Run once daily to scrape jobs and score them against your resume.

HOW TO USE:
1. Run manually:        python scheduler.py
2. Schedule on Windows: Task Scheduler → run "python scheduler.py" daily at 7am
3. Schedule on Mac/Linux: cron → 0 7 * * * python /path/to/scheduler.py

Pipeline:
  Step 1 — Scrape fresh jobs from SEEK (Data/Business/Reporting Analyst, All Australia, 24hr)
  Step 2 — Layer 2 AI eligibility check (catches ambiguous visa/clearance phrasing)
  Step 3 — Score eligible jobs against your resume
  Results in jobs.db → shown in Streamlit app
"""

import os
import sys
import json
import re
from dotenv import load_dotenv

load_dotenv()

# Ensure bare imports (from scraper import ..., from database import ...)
# resolve correctly regardless of what cwd the process was launched from.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from scraper import scrape_now
from database import get_all_unscored_jobs, update_job_score, mark_ineligible, init_db

# ── Resume text ───────────────────────────────────────────────────────────────
RESUME_TEXT = """
Data Analyst with experience extracting, transforming, and analysing data to drive business decisions.
Proven ability to work with large and complex datasets across diverse business problems,
delivering end-to-end analytical solutions that translate into measurable outcomes.

Skills:
Tools & Analysis: SQL, Python (pandas, NumPy, API integration), R, Power BI (DAX), Microsoft Fabric (Lakehouse architecture, ETL pipelines)
Delivery & Stakeholder: Cross-functional engagement, requirements gathering, data quality, documentation

Experience:
Operations Support Officer - Greater Western Water
- Contributed to $80M in recovered revenue through data quality validation across high-volume customer billing data
- Maintained 100% QA accuracy and full SLA compliance
- Trained 9 team members in data validation and governance practices

Data Analyst - Women4STEM
- Delivered organisation first sponsor dataset integrating 8 years of records (Python, Power Query)
- Improved sponsor retention from 70% to 80% via Power BI executive dashboard used by CEO and COO
- Automated data extraction across 25+ programs integrating 3 third-party platforms (Python, API pipelines)
- Directed migration to Microsoft Fabric with Lakehouse architecture and automated refresh

Business Analyst - IntelliPharm
- Identified trends across inventory movement for 4300+ distribution points (Python)
- Transformed 22.5M row dataset cutting runtime from 32 mins to 5 secs improving accuracy from 43% to 80% (SQL, Python)
- Incorporated geospatial weighting across 200 pilot sites raising accuracy to 85% projecting $11M annual savings
- Conducted stakeholder workshops maintaining data integrity across 5200 products

Supply Chain Operations Analyst - Flipkart
- Managed 10 person team within 500+ employee warehouse monitoring KPIs during peak season
- Identified bottlenecks contributing to 10% cycle time reduction and $500K annual savings

Projects:
Analytiqal - browser-based analytics platform with 70+ automated features

Education:
Master of Analytics, RMIT University
Bachelor of Economics (Honours), University of Delhi
"""


# ── Scoring ───────────────────────────────────────────────────────────────────

def compute_score(definite: list, inferred: list, missing: list, seniority: str) -> int:
    """
    Compute a match score from 0-100 based on skill coverage and seniority fit.

    Why not let the LLM produce the score directly?
    LLMs produce bucket scores (20, 40, 60, 80) with no consistency between
    calls. Computing it ourselves from definite/inferred/missing gives a smooth,
    auditable distribution where every point difference means something.

    Weights:
      definite = 1.0  (confirmed present in resume)
      inferred = 0.6  (likely present based on related experience)
      missing  = 0.0  (not present)

    Seniority penalty:
      low  = -15  (role wants junior, good fit)  → actually no penalty, this is fine
      high = -10  (role wants senior, harder to compete)
      mid  = 0    (baseline)

    Score is clamped to 0-100 and rounded to an integer.
    """
    total = len(definite) + len(inferred) + len(missing)
    if total == 0:
        return 0

    weighted = len(definite) * 1.0 + len(inferred) * 0.6
    base_score = (weighted / total) * 100

    # Seniority adjustment — penalise roles above the candidate's level
    penalty = 0
    if seniority == "high":
        penalty = 10
    # "low" is fine — graduate/junior roles are the target
    # "mid" is the default, no penalty

    score = base_score - penalty
    return max(0, min(100, round(score)))


# ── Eligibility check ─────────────────────────────────────────────────────────

def run_eligibility_check(jobs: list) -> tuple[list, list]:
    """
    Layer 2: AI eligibility check on jobs that passed the Layer 1 keyword scan.
    Catches ambiguous phrasing the keyword list misses.
    Returns (eligible_jobs, ineligible_jobs) — ineligible are marked in DB.
    """
    from ai_calls import check_work_eligibility

    eligible = []
    ineligible = []

    print(f"\nRunning AI eligibility check on {len(jobs)} jobs...")

    for job in jobs:
        try:
            result = check_work_eligibility(job["description"])
            if result.get("eligible", True):
                eligible.append(job)
            else:
                reason = result.get("reason", "unknown")
                print(f"  ✗ Ineligible — {job['title']} at {job['company']} | {reason}")
                ineligible.append(job)
                mark_ineligible(job["job_id"], reason)
        except Exception as e:
            # If the AI call itself fails, default to eligible so we don't miss jobs
            print(f"  ! Check failed for {job['title']}: {e} — defaulting to eligible")
            eligible.append(job)

    print(f"  Eligible: {len(eligible)} | Filtered out: {len(ineligible)}")
    return eligible, ineligible


# ── Scoring ───────────────────────────────────────────────────────────────────

def score_jobs_against_resume(jobs: list):
    """
    Score eligible jobs against the resume.

    The LLM returns definite/inferred/missing skill lists and a seniority_match
    field. We compute the final integer score ourselves via compute_score() for
    consistency — LLM-generated scores are too bucket-y to be useful for ranking.
    """
    import anthropic

    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        print("ERROR: ANTHROPIC_API_KEY not found in .env")
        return

    client = anthropic.Anthropic(api_key=api_key)

    if not jobs:
        print("No jobs to score.")
        return

    print(f"\nScoring {len(jobs)} jobs...")

    for job in jobs:
        try:
            prompt = (
                "You are matching a resume against a job description.\n\n"
                f"Resume:\n{RESUME_TEXT[:3000]}\n\n"
                f"Job Title: {job['title']} at {job['company']}\n"
                f"Job Description:\n{job['description'][:2000]}\n\n"
                "Classify each JD requirement as:\n"
                "- definite: clearly present in the resume (exact or near match)\n"
                "- inferred: likely present based on related experience\n"
                "- missing: not present and cannot be inferred\n\n"
                "Also classify seniority_match as:\n"
                "- low: role is junior/graduate level, good fit for this candidate\n"
                "- mid: role is mid-level, reasonable fit\n"
                "- high: role is senior/specialist, harder to compete\n\n"
                "Return ONLY valid JSON, no other text:\n"
                "{\n"
                '  "definite": [],\n'
                '  "inferred": [],\n'
                '  "missing": [],\n'
                '  "seniority_match": "mid"\n'
                "}"
            )

            msg = client.messages.create(
                model="claude-haiku-4-5-20251001",
                max_tokens=500,
                messages=[{"role": "user", "content": prompt}]
            )

            raw = msg.content[0].text.strip()
            raw = re.sub(r'^```json\s*', '', raw)
            raw = re.sub(r'```$', '', raw).strip()
            result = json.loads(raw)

            definite = result.get("definite", [])
            inferred = result.get("inferred", [])
            missing = result.get("missing", [])
            seniority = result.get("seniority_match", "mid")

            # Compute score from lists — do not trust any LLM-generated integer score
            score = compute_score(definite, inferred, missing, seniority)

            update_job_score(job["job_id"], score, definite, missing)
            print(f"  ✓ {job['title']} at {job['company']} — {score}% "
                  f"({len(definite)} definite, {len(inferred)} inferred, {len(missing)} missing, seniority={seniority})")

        except Exception as e:
            print(f"  ✗ Error scoring {job['title']}: {e}")
            continue


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    print("=" * 55)
    print("  Arlo Daily Job Scraper")
    print("  Targets: Data Analyst | Business Analyst | Reporting Analyst")
    print("  Scope:   All Australia | Last 24 hours | Junior-Mid only")
    print("=" * 55)

    init_db()

    print("\nStep 1: Scraping fresh jobs from SEEK...")
    new_jobs = scrape_now()
    print(f"New jobs added to database: {new_jobs}")

    print("\nStep 2: Running AI eligibility check...")
    unscored = get_all_unscored_jobs()
    if unscored:
        eligible_jobs, _ = run_eligibility_check(unscored)
    else:
        eligible_jobs = []
        print("  No unscored jobs found.")

    print("\nStep 3: Scoring eligible jobs against your resume...")
    score_jobs_against_resume(eligible_jobs)

    print("\n" + "=" * 55)
    print("  Done. Open Streamlit to see today's top matches.")
    print("=" * 55)


if __name__ == "__main__":
    main()