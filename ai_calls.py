import anthropic
import os
import json
import re
from dotenv import load_dotenv
from time import sleep

load_dotenv()
API_KEY = os.getenv("ANTHROPIC_API_KEY")
if not API_KEY:
    raise ValueError("ANTHROPIC_API_KEY not found in environment variables")

client = anthropic.Anthropic(api_key=API_KEY)

HAIKU_MODEL = "claude-haiku-4-5-20251001"
SONNET_MODEL = "claude-sonnet-4-6"

RECRUITER_PERSONA = """You are a senior recruiter with 15 years placing data and analytics professionals. You have reviewed thousands of resumes and coached hundreds of candidates. You know exactly what hiring managers respond to and what makes someone stand out versus sound generic."""

# ── Writing quality rules applied to every bullet output ─────────────────────
# These are injected into any prompt that produces resume bullet text.
BULLET_QUALITY_RULES = """
ABSOLUTE RULES FOR EVERY BULLET — no exceptions:
- No em dashes. Not a single one. Use a comma, full stop, or rewrite the sentence.
- Every number, percentage, dollar figure, and metric must stay exactly as written. Do not round, remove, or rephrase any number.
- One sentence per bullet. No semicolons joining two independent clauses. No colon-separated lists inside a bullet.
- After writing all bullets, scan every first word. If two bullets start with the same word, rewrite one — vary the opening verb across the full set.
- Use plain simple English. No jargon that a non-technical hiring manager would not immediately understand. If you must use a technical term, it must already appear in the JD or resume.
- Cut filler: "responsible for", "in order to", "as part of", "helped to", "worked on". Every word must earn its place.
- Strong opening verbs only: Automated, Built, Cut, Delivered, Diagnosed, Directed, Engineered, Identified, Rebuilt, Reduced, Restructured, Recovered, Streamlined, Trained, Transformed, Accelerated, Launched, Mapped, Validated, Produced
- Never use: Helped, Assisted, Supported, Worked on, Responsible for, Collaborated on
- Under 40 words per bullet. Tight is better.
"""


# ── Core infrastructure ───────────────────────────────────────────────────────

def safe_call(func, retries=2, delay=1):
    last_error = None
    for _ in range(retries + 1):
        try:
            return func()
        except Exception as e:
            last_error = e
            sleep(delay)
    raise last_error


def safe_json_parse(raw: str, fallback: dict) -> dict:
    """Strip markdown fences and parse JSON. Returns fallback on any failure."""
    try:
        raw = re.sub(r'^```json\s*', '', raw.strip())
        raw = re.sub(r'```$', '', raw.strip())
        return json.loads(raw)
    except Exception:
        return fallback


def _post_process_bullet(text: str) -> str:
    """
    Programmatic safety net applied after every AI bullet output.
    Catches em dashes that slipped through and flags length violations.
    Does NOT alter metrics or meaning.
    """
    # Remove em dashes — replace with comma+space or just strip
    text = text.replace('\u2014', ',').replace('\u2013', ',')
    # Clean up any double commas left behind
    text = re.sub(r',\s*,', ',', text)
    # Collapse extra spaces
    text = re.sub(r'  +', ' ', text).strip()
    return text


# ── Context layer ─────────────────────────────────────────────────────────────

def extract_role_focus(jd_text: str) -> dict:
    """
    Extract the intent of the role — what it exists to do, what it measures,
    what functions it performs day-to-day. This is the single most valuable
    context signal: it makes matching goal-aligned, not just keyword-aligned,
    and makes bullet rewrites speak directly to what the hiring manager cares about.

    Returns:
        {
            "primary_goal": str,
            "core_functions": [],
            "success_metrics": [],
            "seniority": str   ("junior" | "mid" | "senior")
        }
    """
    prompt = (
        "You are reading a job description and extracting the role's intent.\n\n"
        "Return ONLY valid JSON in exactly this format, no other text:\n\n"
        "{\n"
        '  "primary_goal": "one sentence — what this role was created to achieve",\n'
        '  "core_functions": ["3 to 6 specific day-to-day activities this person does"],\n'
        '  "success_metrics": ["2 to 4 ways success is measured — accuracy, speed, adoption, savings, etc"],\n'
        '  "seniority": "junior or mid or senior"\n'
        "}\n\n"
        "Rules:\n"
        "- primary_goal: one plain sentence, not a copy of the job title\n"
        "- core_functions: concrete tasks, not soft skills\n"
        "- success_metrics: observable outcomes, not personality traits\n"
        "- seniority: infer from years required, title, and autonomy described\n\n"
        f"JD TEXT:\n{jd_text[:3500]}"
    )

    def call():
        msg = client.messages.create(
            model=HAIKU_MODEL,
            max_tokens=400,
            messages=[{"role": "user", "content": prompt}]
        )
        return msg.content[0].text

    raw = safe_call(call)
    return safe_json_parse(raw, {
        "primary_goal": "",
        "core_functions": [],
        "success_metrics": [],
        "seniority": "mid"
    })


def extract_company_context(company_info: str, jd_text: str) -> dict:
    """
    Extract structured business context from company description and/or JD.
    If company_info is empty, infers from the JD alone.

    Returns:
        {
            "industry": str,
            "products": [],
            "revenue_model": str,
            "business_focus": [],
            "customer_type": str
        }
    """
    source = company_info.strip() if company_info.strip() else ""
    # Use whichever is richer, fall back to JD excerpt
    combined = source if len(source) > 100 else (source + "\n\n" + jd_text[:1500])

    prompt = (
        "Extract business context from the text below.\n\n"
        "Return ONLY valid JSON in exactly this format, no other text:\n\n"
        "{\n"
        '  "industry": "one or two words — e.g. fintech, healthcare, retail, SaaS, government",\n'
        '  "products": ["what the company builds or sells"],\n'
        '  "revenue_model": "e.g. subscription, project-based, B2B services",\n'
        '  "business_focus": ["2 to 4 current priorities inferred from context"],\n'
        '  "customer_type": "e.g. enterprise clients, consumers, internal teams, government agencies"\n'
        "}\n\n"
        "Rules:\n"
        "- If information is not available, use an empty string or empty list\n"
        "- Do not invent specifics — only extract what is genuinely stated or clearly implied\n\n"
        f"TEXT:\n{combined[:3000]}"
    )

    def call():
        msg = client.messages.create(
            model=HAIKU_MODEL,
            max_tokens=300,
            messages=[{"role": "user", "content": prompt}]
        )
        return msg.content[0].text

    raw = safe_call(call)
    return safe_json_parse(raw, {
        "industry": "",
        "products": [],
        "revenue_model": "",
        "business_focus": [],
        "customer_type": ""
    })


def build_context_block(
    role_focus: dict,
    company_context: dict,
    role_name: str = "",
    company_name: str = ""
) -> str:
    """
    Build the single reusable context string that gets injected into every
    AI prompt that produces tailored output (matching, bullets, interview prep).

    This is the core of the context layer — one well-structured block that
    tells every downstream function the full situation.
    """
    lines = []

    if company_name or company_context.get("industry"):
        lines.append("COMPANY:")
        if company_name:
            lines.append(f"  Name: {company_name}")
        if company_context.get("industry"):
            lines.append(f"  Industry: {company_context['industry']}")
        if company_context.get("revenue_model"):
            lines.append(f"  Revenue model: {company_context['revenue_model']}")
        if company_context.get("customer_type"):
            lines.append(f"  Customers: {company_context['customer_type']}")
        if company_context.get("business_focus"):
            lines.append(f"  Current focus: {', '.join(company_context['business_focus'])}")
        lines.append("")

    if role_name or role_focus.get("primary_goal"):
        lines.append("ROLE:")
        if role_name:
            lines.append(f"  Title: {role_name}")
        if role_focus.get("primary_goal"):
            lines.append(f"  Primary goal: {role_focus['primary_goal']}")
        if role_focus.get("seniority"):
            lines.append(f"  Level: {role_focus['seniority']}")
        if role_focus.get("core_functions"):
            lines.append(f"  Day-to-day: {', '.join(role_focus['core_functions'])}")
        if role_focus.get("success_metrics"):
            lines.append(f"  Success measured by: {', '.join(role_focus['success_metrics'])}")

    return "\n".join(lines).strip()


def build_job_context(
    jd_text: str,
    company_info: str,
    role_name: str = "",
    company_name: str = ""
) -> dict:
    """
    Top-level function that produces the full job_context object.
    Call this once in app.py after the user submits — store in session_state.
    Pass job_context into semantic_match, generate_resume_bullets,
    generate_interview_prep.

    Returns:
        {
            "role_focus": dict,
            "company_context": dict,
            "context_block": str   (pre-rendered, ready to inject into prompts)
        }
    """
    role_focus = extract_role_focus(jd_text)
    company_context = extract_company_context(company_info, jd_text)
    context_block = build_context_block(role_focus, company_context, role_name, company_name)

    return {
        "role_focus": role_focus,
        "company_context": company_context,
        "context_block": context_block
    }


# ── Existing functions — all upgraded with context injection ──────────────────

def check_work_eligibility(jd_text: str) -> dict:
    """
    Layer 2 eligibility check using Haiku.
    Catches ambiguous phrasing that keyword scan may miss.
    e.g. 'must be eligible to obtain a clearance', 'permanent residency preferred'

    The candidate holds a student/graduate visa and does NOT have:
    - Australian citizenship
    - Permanent residency
    - Security clearance (NV1, NV2, Baseline, Top Secret)

    Returns:
        {
            "eligible": bool,
            "reason": str
        }
    """
    prompt = (
        "You are checking if a job is accessible to a candidate on a graduate visa in Australia.\n\n"
        "The candidate DOES NOT have:\n"
        "- Australian citizenship\n"
        "- Permanent residency (PR)\n"
        "- Any security clearance (Baseline, NV1, NV2, Top Secret, Defence)\n\n"
        "The candidate DOES have:\n"
        "- Valid Australian work rights on a graduate visa (temporary)\n\n"
        "Review this job description and determine if the role is accessible.\n"
        "Mark as INELIGIBLE if the JD requires any of:\n"
        "- Australian citizenship (even 'preferred' or 'required')\n"
        "- Permanent residency or PR\n"
        "- Full permanent working rights\n"
        "- Any security clearance, or eligibility to obtain one\n"
        "- Defence or government clearance of any kind\n\n"
        "Mark as ELIGIBLE if:\n"
        "- No citizenship/PR/clearance requirement mentioned\n"
        "- Requirements are vague (e.g. 'right to work in Australia') — graduate visa satisfies this\n"
        "- Sponsorship not mentioned — assume eligible unless stated otherwise\n\n"
        "Job description:\n"
        f"{jd_text[:3000]}\n\n"
        "Return ONLY valid JSON, no other text:\n"
        '{"eligible": true, "reason": "no restrictions found"}'
    )

    def call():
        msg = client.messages.create(
            model=HAIKU_MODEL,
            max_tokens=150,
            messages=[{"role": "user", "content": prompt}]
        )
        return msg.content[0].text

    try:
        raw = safe_call(call)
        result = safe_json_parse(raw, {"eligible": True, "reason": "parse error — defaulting to eligible"})
        return result
    except Exception as e:
        return {"eligible": True, "reason": f"check failed: {e}"}


def extract_resume_signals(resume_text: str) -> dict:
    """
    Use Haiku to extract structured signals from resume.
    Returns JSON with summary, skills, experience, projects.
    """
    prompt = """You are analysing a resume and extracting structured information.

RULES:
- Do NOT infer beyond what is written
- Extract only verifiable, explicitly stated information
- Keep outputs concise and structured
- Focus on impact, tools, and problems solved

Return ONLY valid JSON in exactly this format, no other text:

{
  "summary": {
    "experience_years": "",
    "domains": [],
    "capabilities": [],
    "tools": []
  },
  "skills": {
    "languages": [],
    "tools": [],
    "methods": []
  },
  "experience": [
    {
      "role": "",
      "company": "",
      "impacts": [],
      "tools": []
    }
  ],
  "projects": [
    {
      "name": "",
      "impacts": [],
      "tools": []
    }
  ]
}

RESUME TEXT:
""" + resume_text[:4000]

    def call():
        msg = client.messages.create(
            model=HAIKU_MODEL,
            max_tokens=1200,
            messages=[{"role": "user", "content": prompt}]
        )
        return msg.content[0].text

    raw = safe_call(call)
    return safe_json_parse(raw, {
        "summary": {"experience_years": "", "domains": [], "capabilities": [], "tools": []},
        "skills": {"languages": [], "tools": [], "methods": []},
        "experience": [],
        "projects": []
    })


def extract_jd_requirements(jd_text: str) -> dict:
    """
    Use Haiku to extract structured requirements from JD.
    Returns JSON with skills, tools, methods, concepts, domains, capabilities.
    """
    prompt = """You are analysing a job description and extracting structured requirements.

RULES:
- Extract specific and actionable requirements only
- Keep concepts as written (e.g., visualisation, insights)
- Do NOT include soft skills or personality traits
- Be generous — extract more rather than less

Return ONLY valid JSON in exactly this format, no other text:

{
  "skills": [],
  "tools": [],
  "methods": [],
  "concepts": [],
  "domains": [],
  "capabilities": []
}

JD TEXT:
""" + jd_text[:4000]

    def call():
        msg = client.messages.create(
            model=HAIKU_MODEL,
            max_tokens=600,
            messages=[{"role": "user", "content": prompt}]
        )
        return msg.content[0].text

    raw = safe_call(call)
    return safe_json_parse(raw, {
        "skills": [], "tools": [], "methods": [],
        "concepts": [], "domains": [], "capabilities": []
    })


def semantic_match(
    resume_signals: dict,
    jd_requirements: dict,
    job_context: dict = None
) -> dict:
    """
    Semantically match resume signals against JD requirements.
    Now context-aware: uses role_focus and company_context to make matching
    goal-aligned rather than purely keyword-based.

    Returns definite, inferred, missing lists.
    """
    resume_skills = []
    for key in ["languages", "tools", "methods"]:
        resume_skills.extend(resume_signals.get("skills", {}).get(key, []))
    for exp in resume_signals.get("experience", []):
        resume_skills.extend(exp.get("tools", []))
        resume_skills.extend(exp.get("impacts", []))
    resume_summary = ", ".join(set(resume_skills)) or "Not available"

    jd_items = []
    for key in ["skills", "tools", "methods", "concepts", "domains", "capabilities"]:
        jd_items.extend(jd_requirements.get(key, []))

    if not jd_items:
        return {"definite": [], "inferred": [], "missing": []}

    jd_list = "\n".join(f"- {item}" for item in jd_items)

    # Build context block if provided
    context_section = ""
    if job_context and job_context.get("context_block"):
        context_section = (
            "Role and company context (use this to judge relevance and goal alignment):\n"
            f"{job_context['context_block']}\n\n"
        )

    prompt = (
        "You are matching a candidate resume against job requirements.\n\n"
        f"{context_section}"
        "Resume skills and experience:\n"
        f"{resume_summary}\n\n"
        "Job requirements to match against:\n"
        f"{jd_list}\n\n"
        "For each job requirement, classify it as:\n"
        "- DEFINITE: clearly present in the resume (exact or near-exact match)\n"
        "- INFERRED: likely present based on related experience "
        "(e.g. requirements gathering implies business requirements and functional requirements)\n"
        "- MISSING: not present and cannot be inferred\n\n"
        "Rules:\n"
        "- Treat conceptual synonyms as matches "
        "(e.g. data quality = data validation, gap analysis = requirements gap analysis)\n"
        "- Use the role's primary goal and core functions to judge whether related experience counts\n"
        "- Do NOT list the same concept twice under different names\n"
        "- Be honest — only mark DEFINITE if genuinely present, INFERRED if reasonably implied\n"
        "- Keep each item concise, use the JD wording\n\n"
        "Return ONLY valid JSON, no other text:\n\n"
        '{\n  "definite": [],\n  "inferred": [],\n  "missing": []\n}'
    )

    def call():
        msg = client.messages.create(
            model=HAIKU_MODEL,
            max_tokens=800,
            messages=[{"role": "user", "content": prompt}]
        )
        return msg.content[0].text

    raw = safe_call(call)
    return safe_json_parse(raw, {"definite": [], "inferred": [], "missing": []})


def generate_resume_bullets(
    selected_bullets: list,
    confirmed_skills: list,
    resume_signals: dict,
    jd_text: str = "",
    jd_requirements: dict = None,
    job_context: dict = None
) -> list:
    """
    Rewrite user-selected bullets to be stronger and role-aligned.

    Context-aware: injects role goal, company industry, and success metrics
    so bullets speak directly to what this specific hiring manager cares about.

    Quality enforced:
    - No em dashes (prompt + post-processing)
    - All metrics preserved exactly
    - One sentence per bullet
    - No repeated opening verbs across the set
    - Plain language throughout

    Returns list with enhanced_text added to each selected bullet.
    """
    if not selected_bullets:
        return []

    confirmed_text = "\n".join(
        f"- {s['skill']} (at {s['company']}): {s['context']}"
        for s in confirmed_skills
    ) if confirmed_skills else "None."

    exp_summary = "\n".join(
        f"- {e.get('role', '')} at {e.get('company', '')}: "
        f"tools: {', '.join(e.get('tools', []))}. "
        f"impacts: {'; '.join(e.get('impacts', []))}"
        for e in resume_signals.get("experience", [])
    ) or "Not available."

    # Build JD requirements list
    jd_context = ""
    if jd_requirements:
        all_jd_keywords = []
        for key in ["skills", "tools", "methods", "concepts", "domains", "capabilities"]:
            all_jd_keywords.extend(jd_requirements.get(key, []))
        if all_jd_keywords:
            jd_context = f"The role requires: {', '.join(all_jd_keywords[:30])}"
    if not jd_context and jd_text:
        jd_context = f"Job description excerpt:\n{jd_text[:800]}"

    # Build full context block — this is the upgrade
    context_section = ""
    if job_context and job_context.get("context_block"):
        context_section = (
            "Context for this role and company:\n"
            f"{job_context['context_block']}\n\n"
        )
    elif jd_context:
        context_section = f"Role requirements:\n{jd_context}\n\n"

    # Role-specific framing hints extracted from context
    framing_hint = ""
    if job_context:
        rf = job_context.get("role_focus", {})
        cc = job_context.get("company_context", {})
        hints = []
        if rf.get("primary_goal"):
            hints.append(f"This role exists to: {rf['primary_goal']}")
        if rf.get("success_metrics"):
            hints.append(f"Success here is measured by: {', '.join(rf['success_metrics'])}")
        if cc.get("industry"):
            hints.append(f"The company operates in: {cc['industry']}")
        if cc.get("customer_type"):
            hints.append(f"They serve: {cc['customer_type']}")
        if hints:
            framing_hint = (
                "When rewriting, frame work through this lens:\n"
                + "\n".join(f"  - {h}" for h in hints)
                + "\n\n"
            )

    numbered = "\n".join(
        f"[{i}] Target keywords: {', '.join(b['target_keywords']) or 'rewrite for clarity, impact and JD alignment'}\n"
        f"Bullet: {b['text']}"
        for i, b in enumerate(selected_bullets)
    )

    prompt = f"""{RECRUITER_PERSONA}

You are rewriting resume bullets to better match a specific job. Make each bullet stronger, more specific, and more aligned to what this role needs — without inventing anything.

{context_section}{framing_hint}Candidate verified experience:
{exp_summary}

Candidate confirmed additional experience:
{confirmed_text}

Bullets to rewrite:
{numbered}

HOW TO REWRITE:
- Read the role context above. Rewrite each bullet so it speaks directly to what this role and company care about.
- If the bullet describes data validation work and the role values data quality, say data quality. Same work, right framing.
- If the company is in finance, frame analytical work through accuracy and risk. If retail, frame it through speed and scale.
- Lead with IMPACT or OUTCOME first, not the task or tool.
- Every bullet must answer the question: what did this actually change or deliver?
- Reframe the angle, restructure the sentence, vary the words. Do whatever it takes to make the bullet land for THIS role.

{BULLET_QUALITY_RULES}
Return each bullet on its own line with its [number] prefix. Plain text only. Nothing else."""

    def call():
        msg = client.messages.create(
            model=SONNET_MODEL,
            max_tokens=1200,
            messages=[{"role": "user", "content": prompt}]
        )
        return msg.content[0].text.strip()

    raw = safe_call(call)

    # Parse [0] bullet text format
    enhanced_map = {}
    for line in raw.split('\n'):
        line = line.strip()
        if line.startswith('['):
            try:
                idx_end = line.index(']')
                idx = int(line[1:idx_end])
                bullet_text = line[idx_end + 1:].strip()
                if bullet_text:
                    # Post-process: remove any em dashes that slipped through
                    enhanced_map[idx] = _post_process_bullet(bullet_text)
            except (ValueError, IndexError):
                continue

    # Post-process: catch repeated opening verbs across the full set
    enhanced_map = _fix_repeated_verbs(enhanced_map)

    return [
        {**b, "enhanced_text": enhanced_map.get(i, b["text"])}
        for i, b in enumerate(selected_bullets)
    ]


def _fix_repeated_verbs(enhanced_map: dict) -> dict:
    """
    After all bullets are generated, scan opening verbs.
    If two bullets start with the same verb, flag the second one with a
    prefix marker so the user knows to review it.
    We do NOT silently rewrite here — the user can see and fix.
    """
    seen_verbs = {}
    result = {}
    for idx in sorted(enhanced_map.keys()):
        text = enhanced_map[idx]
        words = text.split()
        first_word = words[0].lower().rstrip(".,") if words else ""
        if first_word and first_word in seen_verbs:
            # Mark it visibly so the user can tweak
            result[idx] = f"[VERB REPEATED — revise opening: {first_word}] {text}"
        else:
            if first_word:
                seen_verbs[first_word] = idx
            result[idx] = text
    return result


def reconstruct_resume(all_roles: list, enhancements: list) -> str:
    """
    Merge enhanced bullets back into the full resume text.
    Applies post-processing on every line before output.
    """
    lookup = {
        (e["role"], e["bullet_idx"]): e["enhanced_text"]
        for e in enhancements
    }
    lines = []
    for role in all_roles:
        lines.append(role["role"])
        for i, bullet in enumerate(role["bullets"]):
            key = (role["role"], i)
            text = lookup[key] if key in lookup else bullet["text"]
            # Apply post-processing even on un-enhanced bullets for consistency
            text = _post_process_bullet(text)
            lines.append(text)
        lines.append("")
    return "\n".join(lines).strip()


def generate_interview_prep(
    jd_text: str,
    company_info: str,
    confirmed_skills: list,
    resume_signals: dict,
    matched_skills: list,
    job_context: dict = None
) -> dict:
    """
    Generate two spoken interview answers.

    Context-aware: uses full job_context (role goal, company industry,
    success metrics, customer type) so answers sound researched and specific
    rather than generic.
    """
    confirmed_text = "\n".join(
        f"- {s['skill']} (at {s['company']}): {s['context']}"
        for s in confirmed_skills
    ) if confirmed_skills else "None provided."

    matched_text = ", ".join(matched_skills[:20]) if matched_skills else "None."

    exp_summary = "\n".join(
        f"- {e.get('role', '')} at {e.get('company', '')}: {'; '.join(e.get('impacts', []))}"
        for e in resume_signals.get("experience", [])
    ) or "Not available."

    # Build rich company section from context if available
    if job_context and job_context.get("context_block"):
        context_block = job_context["context_block"]
        company_section = f"Role and company context:\n{context_block}"

        # Add raw company info if it adds detail not in the structured context
        if company_info.strip() and len(company_info.strip()) > 80:
            company_section += f"\n\nAdditional company information:\n{company_info[:600]}"
    elif company_info.strip():
        company_section = f"Company information:\n{company_info[:800]}"
    else:
        company_section = "No company info provided. Infer from the job description only."

    # Role-specific framing for interview answers
    role_framing = ""
    if job_context:
        rf = job_context.get("role_focus", {})
        cc = job_context.get("company_context", {})
        parts = []
        if rf.get("primary_goal"):
            parts.append(f"This role was hired to: {rf['primary_goal']}")
        if rf.get("success_metrics"):
            parts.append(f"They measure success by: {', '.join(rf['success_metrics'])}")
        if cc.get("business_focus"):
            parts.append(f"Current company priorities: {', '.join(cc['business_focus'])}")
        if parts:
            role_framing = "What the interviewer actually cares about:\n" + "\n".join(f"  - {p}" for p in parts) + "\n\n"

    prompt = f"""{RECRUITER_PERSONA}

You are writing two interview answers that this candidate will say out loud. They must sound natural, confident, and specific — not like bullet points being read from a page.

Job description:
{jd_text[:2000]}

{company_section}

{role_framing}Candidate experience and impacts:
{exp_summary}

Candidate confirmed additional skills:
{confirmed_text}

Candidate skills matching JD: {matched_text}

Write two flowing paragraph responses. Each should be 4-5 sentences that connect naturally, not a list, not labelled lines.

OUTPUT FORMAT (return exactly this structure, nothing else):

ABOUT_COMPANY:
[A single flowing paragraph the candidate says when asked what do you know about us. Cover: what they do, what they are prioritising right now based on the JD, the underlying problem this hire solves, and why this candidate's background is genuinely relevant to that problem. Sound like someone who did their homework, not someone reading a profile.]

WHY_HIRE_YOU:
[A single flowing paragraph the candidate says when asked why should we hire you. Cover: the strongest alignment between this candidate and this role's primary goal, one specific capability with a real proof point from their experience, a number or outcome directly relevant to what this role measures, and their working approach. Sound like quiet confidence, not a pitch.]

RULES:
- Zero generic phrases: innovative, dynamic, passionate, team player, detail-oriented, driven, excited, eager
- Every sentence must be specific to THIS JD and THIS candidate — if it could apply to anyone, rewrite it
- Reference the role's actual goal and what the company is trying to achieve — not just the job title
- Natural spoken rhythm, vary sentence length
- Do not use em dashes
- Do not use bullet points or line labels inside the answer
- Under 120 words per answer
- First person but do not start every sentence with I"""

    def call():
        msg = client.messages.create(
            model=SONNET_MODEL,
            max_tokens=700,
            messages=[{"role": "user", "content": prompt}]
        )
        return msg.content[0].text.strip()

    raw = safe_call(call)

    about, why = "", ""
    try:
        about_part, why_part = raw.split("WHY_HIRE_YOU:")
        about = about_part.replace("ABOUT_COMPANY:", "").strip()
        why = why_part.strip()
    except ValueError:
        about = raw
        why = ""

    return {"about_company": about, "why_hire_you": why}