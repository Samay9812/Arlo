import streamlit as st
import os
from dotenv import load_dotenv

from utils.parser import (
    extract_text_from_pdf, extract_sections,
    truncate_text, extract_roles_and_bullets
)
from utils.matcher import match_keywords, tag_bullets_with_keywords
from utils.ai_calls import (
    extract_resume_signals, extract_jd_requirements,
    semantic_match, generate_resume_bullets, reconstruct_resume,
    generate_interview_prep, build_job_context
)
from utils.tracker import save_application
from utils.database import get_top_jobs, mark_applied, get_job_count_today, init_db

load_dotenv()

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Arlo — Resume Tailor",
    page_icon="✦",
    layout="centered",
    initial_sidebar_state="collapsed"
)

# ── Global styles ─────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Serif+Display:ital@0;1&family=DM+Sans:wght@300;400;500&display=swap');

/* Base */
html, body, [class*="css"] {
    font-family: 'DM Sans', sans-serif;
    background-color: #F5F7FA;
    color: #1a1a2e;
}

/* Hide Streamlit chrome */
#MainMenu, footer, header { visibility: hidden; }
.block-container { padding-top: 2rem; padding-bottom: 3rem; max-width: 760px; }

/* App title */
.arlo-title {
    font-family: 'DM Serif Display', serif;
    font-size: 2.8rem;
    color: #F5C842;
    letter-spacing: -0.5px;
    margin-bottom: 0;
    line-height: 1.1;
}
.arlo-sub {
    font-size: 0.95rem;
    color: #6B7A99;
    margin-top: 4px;
    margin-bottom: 2rem;
    font-weight: 300;
}

/* Cards */
.card {
    background: #FFFFFF;
    border: 1px solid #DDE3EE;
    border-radius: 12px;
    padding: 1.5rem;
    margin-bottom: 1rem;
}
.card-success {
    background: #EDFAF3;
    border: 1px solid #A8DFC0;
    border-radius: 12px;
    padding: 1.2rem 1.5rem;
    margin-bottom: 0.6rem;
}
.card-neutral {
    background: #FFFFFF;
    border: 1px solid #DDE3EE;
    border-radius: 10px;
    padding: 1rem 1.2rem;
    margin-bottom: 0.5rem;
}

/* Context insight card */
.context-card {
    background: #F0F4FF;
    border: 1px solid #C7D4F5;
    border-radius: 10px;
    padding: 1rem 1.2rem;
    margin-bottom: 1rem;
    font-size: 0.82rem;
    color: #3A4560;
    line-height: 1.6;
}
.context-label {
    font-size: 0.68rem;
    font-weight: 500;
    letter-spacing: 1.2px;
    text-transform: uppercase;
    color: #1a4fba;
    margin-bottom: 0.3rem;
}

/* Score badge */
.score-high { color: #16A34A; font-family: 'DM Serif Display', serif; font-size: 2.2rem; }
.score-mid  { color: #F5C842; font-family: 'DM Serif Display', serif; font-size: 2.2rem; }
.score-low  { color: #DC2626; font-family: 'DM Serif Display', serif; font-size: 2.2rem; }

/* Section labels */
.section-label {
    font-size: 0.7rem;
    font-weight: 500;
    letter-spacing: 1.5px;
    text-transform: uppercase;
    color: #6B7A99;
    margin-bottom: 0.5rem;
}
.section-title {
    font-family: 'DM Serif Display', serif;
    font-size: 1.5rem;
    color: #1a1a2e;
    margin-bottom: 0.25rem;
}

/* Keyword pills */
.pill-green {
    display: inline-block;
    background: #EDFAF3;
    border: 1px solid #A8DFC0;
    color: #16A34A;
    border-radius: 20px;
    padding: 2px 10px;
    font-size: 0.75rem;
    margin: 2px;
}
.pill-amber {
    display: inline-block;
    background: #FFFBEB;
    border: 1px solid #FCD34D;
    color: #B45309;
    border-radius: 20px;
    padding: 2px 10px;
    font-size: 0.75rem;
    margin: 2px;
}
.pill-red {
    display: inline-block;
    background: #FEF2F2;
    border: 1px solid #FECACA;
    color: #DC2626;
    border-radius: 20px;
    padding: 2px 10px;
    font-size: 0.75rem;
    margin: 2px;
}
.pill-blue {
    display: inline-block;
    background: #EFF6FF;
    border: 1px solid #BFDBFE;
    color: #1a4fba;
    border-radius: 20px;
    padding: 2px 10px;
    font-size: 0.75rem;
    margin: 2px;
}

/* Bullet cards */
.bullet-matched {
    background: #EDFAF3;
    border-left: 3px solid #22C55E;
    border-radius: 8px;
    padding: 10px 14px;
    margin-bottom: 8px;
    font-size: 0.9rem;
    line-height: 1.5;
}
.bullet-unmatched {
    background: #FFFFFF;
    border-left: 3px solid #DDE3EE;
    border-radius: 8px;
    padding: 10px 14px;
    margin-bottom: 8px;
    font-size: 0.9rem;
    line-height: 1.5;
}
.bullet-badges { margin-top: 6px; }

/* Role header */
.role-header {
    font-family: 'DM Serif Display', serif;
    font-size: 1.05rem;
    color: #1a4fba;
    margin: 1.2rem 0 0.5rem 0;
    padding-bottom: 4px;
    border-bottom: 1px solid #232E45;
}

/* Progress steps */
.step-done  { color: #16A34A; font-size: 0.8rem; text-align: center; }
.step-now   { color: #1a4fba; font-size: 0.8rem; text-align: center; font-weight: 500; }
.step-next  { color: #9CA3AF; font-size: 0.8rem; text-align: center; }

/* Divider */
.arlo-divider {
    border: none;
    border-top: 1px solid #DDE3EE;
    margin: 1.5rem 0;
}

/* Streamlit overrides */
.stTextArea textarea, .stTextInput input {
    background-color: #FFFFFF !important;
    border: 1px solid #DDE3EE !important;
    border-radius: 8px !important;
    color: #1a1a2e !important;
    font-family: 'DM Sans', sans-serif !important;
}
.stTextArea textarea:focus, .stTextInput input:focus {
    border-color: #1a4fba !important;
    box-shadow: 0 0 0 2px rgba(26,79,186,0.15) !important;
}
.stButton > button {
    background: #F5C842 !important;
    color: #0F1623 !important;
    border: none !important;
    border-radius: 8px !important;
    font-family: 'DM Sans', sans-serif !important;
    font-weight: 500 !important;
    padding: 0.6rem 1.5rem !important;
    transition: opacity 0.2s !important;
}
.stButton > button:hover { opacity: 0.85 !important; }
.stButton > button[kind="secondary"] {
    background: #FFFFFF !important;
    color: #1a1a2e !important;
    border: 1px solid #DDE3EE !important;
}
.stButton > button[kind="secondary"]:hover {
    border-color: #1a4fba !important;
    color: #1a4fba !important;
    opacity: 1 !important;
}
.stCheckbox label { color: #E8E4DC !important; font-size: 0.9rem !important; }
.stMultiSelect > div { background: #FFFFFF !important; border-color: #DDE3EE !important; }
.stFileUploader {
    background: #F5F7FA !important;
    border: 1px dashed #9CA3AF !important;
    border-radius: 10px !important;
}
label, .stMarkdown p { color: #4B5563 !important; }
.stSpinner > div { border-top-color: #1a4fba !important; }
</style>
""", unsafe_allow_html=True)


# ── Session state ─────────────────────────────────────────────────────────────
def init_state():
    defaults = {
        "screen": 1,
        "resume_text": "",
        "resume_sections": {},
        "resume_signals": {},
        "jd_text": "",
        "jd_requirements": {},
        "job_context": {},        # NEW: unified context object
        "match_result": {},
        "tagged_roles": [],
        "confirmed_skills": [],
        "selected_bullets": [],
        "resume_bullets": "",
        "about_company": "",
        "why_hire_you": "",
        "company_name": "",
        "role_name": "",
        "company_info": "",
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val

init_state()


# ── Helpers ───────────────────────────────────────────────────────────────────
def go_to(n):
    st.session_state.screen = n
    st.rerun()

def reset_app():
    for k in list(st.session_state.keys()):
        del st.session_state[k]
    st.rerun()

def show_progress():
    steps = ["Upload", "Match", "Resume", "Interview", "Apply"]
    cur = st.session_state.screen - 1
    cols = st.columns(len(steps))
    for i, (col, step) in enumerate(zip(cols, steps)):
        with col:
            if i < cur:
                st.markdown(f"<p class='step-done'>✓ {step}</p>", unsafe_allow_html=True)
            elif i == cur:
                st.markdown(f"<p class='step-now'>● {step}</p>", unsafe_allow_html=True)
            else:
                st.markdown(f"<p class='step-next'>○ {step}</p>", unsafe_allow_html=True)
    st.markdown("<hr class='arlo-divider'>", unsafe_allow_html=True)


def render_context_insight(job_context: dict):
    """
    Show a compact role/company context card on screen 2 so the user can
    see what Arlo understood about the role before they do anything.
    """
    if not job_context:
        return
    rf = job_context.get("role_focus", {})
    cc = job_context.get("company_context", {})

    parts = []
    if rf.get("primary_goal"):
        parts.append(f"<b>Role goal:</b> {rf['primary_goal']}")
    if cc.get("industry"):
        parts.append(f"<b>Industry:</b> {cc['industry']}")
    if rf.get("success_metrics"):
        parts.append(f"<b>Success measured by:</b> {', '.join(rf['success_metrics'])}")
    if cc.get("business_focus"):
        parts.append(f"<b>Company focus:</b> {', '.join(cc['business_focus'][:3])}")

    if parts:
        body = "<br>".join(parts)
        st.markdown(f"""
        <div class='context-card'>
            <p class='context-label'>What Arlo understood about this role</p>
            {body}
        </div>
        """, unsafe_allow_html=True)


# ── Screen 1: Upload ──────────────────────────────────────────────────────────
def screen_upload():
    col_title, col_nav = st.columns([3, 1])
    with col_title:
        st.markdown("<p class='arlo-title'>Arlo</p>", unsafe_allow_html=True)
        st.markdown("<p class='arlo-sub'>Your AI-powered job application assistant — built for people who take applications seriously.</p>", unsafe_allow_html=True)
    with col_nav:
        st.markdown("<br>", unsafe_allow_html=True)
        if st.button("📋 Daily Jobs", use_container_width=True):
            go_to(6)

    st.markdown("<div class='card'>", unsafe_allow_html=True)
    st.markdown("<p class='section-label'>Step 1 of 5 — Your resume</p>", unsafe_allow_html=True)
    tab_upload, tab_paste = st.tabs(["Upload PDF", "Paste text"])
    uploaded_file = None
    pasted_text = ""
    with tab_upload:
        uploaded_file = st.file_uploader("Upload your resume", type=["pdf"], label_visibility="collapsed")
    with tab_paste:
        pasted_text = st.text_area("Paste your resume text here", height=280, placeholder="Copy and paste your resume content here...", label_visibility="collapsed")
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown("<div class='card'>", unsafe_allow_html=True)
    st.markdown("<p class='section-label'>Step 2 of 5 — The role</p>", unsafe_allow_html=True)
    col1, col2 = st.columns(2)
    with col1:
        company_name = st.text_input("Company name", placeholder="e.g. Name")
    with col2:
        role_name = st.text_input("Role title", placeholder="e.g. Data Analyst")
    jd_input = st.text_area("Job description", height=220, placeholder="Paste the full job description here...")
    company_info = st.text_area(
        "About the company (optional — paste from their website)",
        height=70,
        placeholder="e.g. About Company..."
    )
    st.markdown("</div>", unsafe_allow_html=True)

    if st.button("Analyse my application →", type="primary", use_container_width=True):
        if not uploaded_file and not pasted_text.strip():
            st.error("Please upload your resume PDF or paste your resume text.")
            return
        if not jd_input.strip():
            st.error("Please paste the job description.")
            return
        if not company_name.strip() or not role_name.strip():
            st.error("Please enter the company name and role title.")
            return

        with st.spinner("Reading your resume..."):
            if uploaded_file:
                resume_text = extract_text_from_pdf(uploaded_file)
            else:
                resume_text = pasted_text.strip()
            resume_sections = extract_sections(resume_text)
            st.session_state.resume_text = resume_text
            st.session_state.resume_sections = resume_sections
            st.session_state.jd_text = jd_input.strip()
            st.session_state.company_name = company_name.strip()
            st.session_state.role_name = role_name.strip()
            st.session_state.company_info = company_info.strip()

        with st.spinner("Extracting structured signals from your resume..."):
            resume_signals = extract_resume_signals(truncate_text(resume_text, 4000))
            st.session_state.resume_signals = resume_signals

        with st.spinner("Extracting requirements from the JD..."):
            jd_requirements = extract_jd_requirements(truncate_text(jd_input, 4000))
            st.session_state.jd_requirements = jd_requirements

        # NEW: build unified context object — role focus + company context
        with st.spinner("Understanding the role and company context..."):
            job_context = build_job_context(
                jd_text=jd_input.strip(),
                company_info=company_info.strip(),
                role_name=role_name.strip(),
                company_name=company_name.strip()
            )
            st.session_state.job_context = job_context

        # Pass job_context into semantic_match so matching is goal-aligned
        with st.spinner("Matching your profile to the role..."):
            ai_match = semantic_match(
                resume_signals,
                jd_requirements,
                job_context=job_context
            )
            match_result = match_keywords(resume_signals, jd_requirements, ai_match_result=ai_match)
            st.session_state.match_result = match_result

            jd_kw_flat = match_result.get("jd_keywords", [])
            exp_text = resume_sections.get("experience", resume_sections.get("full", ""))
            roles = extract_roles_and_bullets(exp_text)
            tagged = tag_bullets_with_keywords(roles, jd_kw_flat)
            st.session_state.tagged_roles = tagged

        go_to(2)


# ── Screen 2: Match ───────────────────────────────────────────────────────────
def screen_match():
    show_progress()

    match = st.session_state.match_result
    score = match.get("score", 0)
    definite = match.get("definite", [])
    inferred = match.get("inferred", [])
    missing = match.get("missing", [])
    tagged_roles = st.session_state.tagged_roles
    job_context = st.session_state.get("job_context", {})

    # ── SCORE ─────────────────────────────────────────────
    score_class = "score-high" if score >= 80 else "score-mid" if score >= 60 else "score-low"

    st.markdown(f"""
    <div class='card' style='text-align:center;padding:2rem'>
        <p class='section-label'>Match score</p>
        <p class='{score_class}'>{score}%</p>
        <p style='color:#7A8399;font-size:0.9rem'>
        {st.session_state.role_name} at {st.session_state.company_name}
        </p>
    </div>
    """, unsafe_allow_html=True)

    # NEW: show what Arlo understood about the role
    render_context_insight(job_context)

    # ── MATCHES (READ ONLY) ───────────────────────────────
    st.markdown("<p class='section-title'>What already matches</p>", unsafe_allow_html=True)

    col1, col2 = st.columns(2)

    with col1:
        st.markdown("<p class='section-label'>✓ Strong matches</p>", unsafe_allow_html=True)
        pills = "".join(f"<span class='pill-green'>{kw}</span>" for kw in definite)
        st.markdown(pills or "<span style='color:#3A4560'>None</span>", unsafe_allow_html=True)

    with col2:
        st.markdown("<p class='section-label'>~ Likely matches</p>", unsafe_allow_html=True)
        confirmed = []
        for kw in inferred:
            checked = st.checkbox(kw, value=True, key=f"inf_{kw}")
            if checked:
                confirmed.append({
                    "skill": kw,
                    "company": "existing",
                    "context": "inferred from experience"
                })

    st.markdown("<hr class='arlo-divider'>", unsafe_allow_html=True)

    # ── MISSING (ACTION AREA) ─────────────────────────────
    st.markdown("<p class='section-title'>Fill the gaps (if applicable)</p>", unsafe_allow_html=True)
    st.markdown("<p style='color:#7A8399;font-size:0.85rem'>Only select if you genuinely have experience.</p>", unsafe_allow_html=True)

    companies = list(set([
        e.get("company", "")
        for e in st.session_state.resume_signals.get("experience", [])
        if e.get("company")
    ]))

    for kw in missing:
        checked = st.checkbox(kw, key=f"miss_{kw}")
        if checked:
            col1, col2 = st.columns([1, 2])

            with col1:
                company_sel = st.selectbox(
                    "Where?",
                    ["Select"] + companies + ["Other"],
                    key=f"co_{kw}"
                )

            with col2:
                context = st.text_input(
                    "What did you do?",
                    key=f"ctx_{kw}",
                    max_chars=250
                )

            if company_sel != "Select" and context.strip():
                confirmed.append({
                    "skill": kw,
                    "company": company_sel,
                    "context": context.strip()
                })

    st.session_state.confirmed_skills = confirmed

    st.markdown("<hr class='arlo-divider'>", unsafe_allow_html=True)

    # ── BULLET SELECTION ──────────────────────────────────
    st.markdown("<p class='section-title'>Enhance your bullets</p>", unsafe_allow_html=True)
    st.markdown("<p style='color:#7A8399;font-size:0.85rem'>Select bullets that need improvement.</p>", unsafe_allow_html=True)

    selected_bullets = []

    for role in tagged_roles:
        st.markdown(f"<p class='role-header'>{role['role']}</p>", unsafe_allow_html=True)

        for i, bullet in enumerate(role["bullets"]):
            hits = bullet["keyword_hits"]

            if hits:
                badges = "".join(f"<span class='pill-green'>{kw}</span>" for kw in hits)
                st.markdown(
                    f"<div class='bullet-matched'>{bullet['text']}<div class='bullet-badges'>{badges}</div></div>",
                    unsafe_allow_html=True
                )
            else:
                select = st.checkbox(bullet["text"], key=f"sel_{role['role']}_{i}")

                if select:
                    kws = st.multiselect(
                        "Add keywords",
                        options=missing + inferred,
                        key=f"kws_{role['role']}_{i}"
                    )

                    selected_bullets.append({
                        "role": role["role"],
                        "bullet_idx": i,
                        "text": bullet["text"],
                        "target_keywords": kws
                    })

    st.session_state.selected_bullets = selected_bullets

    # ── ACTION ────────────────────────────────────────────
    st.markdown("<hr class='arlo-divider'>", unsafe_allow_html=True)

    col_back2, col_next2 = st.columns([1, 2])
    with col_back2:
        if st.button("← Back", key="back2", use_container_width=True):
            go_to(1)
    with col_next2:
        generate_clicked = st.button("Generate improved bullets →", type="primary", use_container_width=True, key="gen2")

    if generate_clicked:
        with st.spinner("Rewriting your bullets..."):
            # Pass job_context so bullet rewrites are role and company aware
            enhancements = generate_resume_bullets(
                selected_bullets=selected_bullets,
                confirmed_skills=confirmed,
                resume_signals=st.session_state.resume_signals,
                jd_text=st.session_state.jd_text,
                jd_requirements=st.session_state.jd_requirements,
                job_context=st.session_state.get("job_context", {})
            )

            final_text = reconstruct_resume(tagged_roles, enhancements)
            st.session_state.resume_bullets = final_text

        go_to(3)


# ── Screen 3: Resume Output ───────────────────────────────────────────────────
def screen_resume():
    show_progress()
    st.markdown("<p class='section-label'>Your tailored bullets</p>", unsafe_allow_html=True)
    st.markdown("<p class='section-title'>Review and copy</p>", unsafe_allow_html=True)
    st.markdown("<p style='color:#6B7A99;font-size:0.85rem;margin-bottom:1rem'>Edit anything below. Copy what you need directly into your resume.</p>", unsafe_allow_html=True)

    # Warn user if verb repetition was flagged
    bullets_text = st.session_state.resume_bullets
    if "[VERB REPEATED" in bullets_text:
        st.warning("One or more bullets start with the same verb. Lines marked [VERB REPEATED] need a quick edit before copying.")

    bullets = st.text_area(
        "Bullets",
        value=bullets_text,
        height=480,
        label_visibility="collapsed"
    )
    st.session_state.resume_bullets = bullets

    st.markdown("<hr class='arlo-divider'>", unsafe_allow_html=True)
    col1, col2 = st.columns([1, 2])
    with col1:
        if st.button("← Back", use_container_width=True):
            go_to(2)
    with col2:
        if st.button("Next: Interview prep →", type="primary", use_container_width=True):
            with st.spinner("Preparing your interview answers..."):
                # Pass job_context so interview answers are role and company aware
                result = generate_interview_prep(
                    jd_text=st.session_state.jd_text,
                    company_info=st.session_state.company_info,
                    confirmed_skills=st.session_state.confirmed_skills,
                    resume_signals=st.session_state.resume_signals,
                    matched_skills=st.session_state.match_result.get("definite", []),
                    job_context=st.session_state.get("job_context", {})
                )
                st.session_state.about_company = result["about_company"]
                st.session_state.why_hire_you = result["why_hire_you"]
            go_to(4)


# ── Screen 4: Interview Prep ──────────────────────────────────────────────────
def screen_interview_prep():
    show_progress()
    st.markdown("<p class='section-label'>Interview preparation</p>", unsafe_allow_html=True)
    st.markdown("<p class='section-title'>Your answers — written to be spoken</p>", unsafe_allow_html=True)
    st.markdown("<p style='color:#6B7A99;font-size:0.85rem;margin-bottom:1.5rem'>Specific to this role and your experience. Edit freely — these are your words.</p>", unsafe_allow_html=True)

    # Show context reminder
    render_context_insight(st.session_state.get("job_context", {}))

    st.markdown("<p class='section-label'>What do you know about this company?</p>", unsafe_allow_html=True)
    about = st.text_area(
        "About company",
        value=st.session_state.about_company,
        height=160,
        label_visibility="collapsed"
    )
    st.session_state.about_company = about

    st.markdown("<p class='section-label' style='margin-top:1rem'>Why should we hire you?</p>", unsafe_allow_html=True)
    why = st.text_area(
        "Why hire you",
        value=st.session_state.why_hire_you,
        height=160,
        label_visibility="collapsed"
    )
    st.session_state.why_hire_you = why

    extra = st.text_area(
        "Add more company context and regenerate (optional)",
        height=100,
        placeholder="Paste anything extra about the company here...",
        label_visibility="visible"
    )

    col_r, col_n = st.columns([1, 2])
    with col_r:
        if extra.strip() and st.button("Regenerate", use_container_width=True):
            with st.spinner("Regenerating..."):
                # Rebuild context with extra company info added
                updated_company_info = st.session_state.company_info + "\n" + extra
                updated_context = build_job_context(
                    jd_text=st.session_state.jd_text,
                    company_info=updated_company_info,
                    role_name=st.session_state.role_name,
                    company_name=st.session_state.company_name
                )
                result = generate_interview_prep(
                    jd_text=st.session_state.jd_text,
                    company_info=updated_company_info,
                    confirmed_skills=st.session_state.confirmed_skills,
                    resume_signals=st.session_state.resume_signals,
                    matched_skills=st.session_state.match_result.get("definite", []),
                    job_context=updated_context
                )
                st.session_state.about_company = result["about_company"]
                st.session_state.why_hire_you = result["why_hire_you"]
                st.rerun()

    st.markdown("<hr class='arlo-divider'>", unsafe_allow_html=True)
    col1, col2 = st.columns([1, 2])
    with col1:
        if st.button("← Back", use_container_width=True):
            go_to(3)
    with col2:
        if st.button("Next: Save application →", type="primary", use_container_width=True):
            go_to(5)


# ── Screen 5: Apply ───────────────────────────────────────────────────────────
def screen_apply():
    show_progress()
    st.markdown("<p class='section-label'>Final step</p>", unsafe_allow_html=True)
    st.markdown("<p class='section-title'>Did you apply?</p>", unsafe_allow_html=True)
    st.markdown("<p style='color:#6B7A99;font-size:0.85rem;margin-bottom:1.5rem'>If you applied, everything gets saved to your tracker automatically — resume, answers, match score, date.</p>", unsafe_allow_html=True)

    col1, col2 = st.columns(2)
    with col1:
        company = st.text_input("Company", value=st.session_state.company_name)
        st.session_state.company_name = company
    with col2:
        role = st.text_input("Role", value=st.session_state.role_name)
        st.session_state.role_name = role

    st.markdown("<hr class='arlo-divider'>", unsafe_allow_html=True)

    col_a, col_b = st.columns(2)
    with col_a:
        if st.button("✓ I Applied — save it", type="primary", use_container_width=True):
            save_application(
                company=st.session_state.company_name,
                role=st.session_state.role_name,
                match_score=st.session_state.match_result.get("score", 0),
                resume_bullets=st.session_state.resume_bullets,
                about_company=st.session_state.about_company,
                why_hire_you=st.session_state.why_hire_you,
                jd_text=st.session_state.jd_text
            )
            st.markdown(f"""
            <div class='card-success'>
                <p style='color:#4ADE80;font-weight:500;margin:0'>Saved to your tracker</p>
                <p style='color:#6B7A99;font-size:0.85rem;margin:4px 0 0'>{st.session_state.role_name} at {st.session_state.company_name} — check applications.xlsx</p>
            </div>
            """, unsafe_allow_html=True)
            st.balloons()
            if st.button("Start next application →", type="primary"):
                reset_app()

    with col_b:
        if st.button("Skip — start fresh", use_container_width=True):
            reset_app()


# ── Screen 6: Daily Jobs ──────────────────────────────────────────────────────
def screen_daily_jobs():
    col_title, col_nav = st.columns([3, 1])
    with col_title:
        st.markdown("<p class='arlo-title'>Daily Jobs</p>", unsafe_allow_html=True)
        st.markdown("<p class='arlo-sub'>Top matched jobs scored against your resume.</p>", unsafe_allow_html=True)
    with col_nav:
        st.markdown("<br>", unsafe_allow_html=True)
        if st.button("Run scraper", use_container_width=True):
            with st.spinner("Starting scraper..."):
                try:
                    import subprocess
                    import sys

                    # Resolve paths relative to this file so it works regardless
                    # of what directory Streamlit was launched from.
                    app_dir = os.path.dirname(os.path.abspath(__file__))
                    utils_dir = os.path.join(app_dir, "utils")
                    scheduler_path = os.path.join(utils_dir, "scheduler.py")

                    # Use the same Python interpreter that is running Streamlit,
                    # and set cwd to utils/ so bare imports inside scheduler.py
                    # (from scraper import ..., from database import ...) resolve.
                    subprocess.Popen(
                        [sys.executable, scheduler_path],
                        cwd=utils_dir
                    )
                    st.success("Scraper started in the background. Refresh this page in 3-5 minutes to see results.")
                except Exception as e:
                    st.error(f"Could not start scraper: {e}")

    today_count = get_job_count_today()
    jobs = get_top_jobs(limit=5, min_score=0)
    st.markdown(f"<p style='color:#6B7A99;font-size:0.85rem'>{today_count} jobs scraped today. Showing top {len(jobs)} matches.</p>", unsafe_allow_html=True)
    st.markdown("<hr class='arlo-divider'>", unsafe_allow_html=True)

    if not jobs:
        st.markdown("""
        <div class='card' style='text-align:center;padding:2rem'>
            <p style='color:#6B7A99;font-size:1rem'>No jobs scored yet</p>
            <p style='color:#9CA3AF;font-size:0.85rem'>Run the scraper or run: <code>python utils/scheduler.py</code> from terminal</p>
        </div>
        """, unsafe_allow_html=True)
    else:
        for job in jobs:
            score = job.get("match_score", 0)
            applied = job.get("applied", 0)
            definite = job.get("definite", [])[:5]
            missing = job.get("missing", [])[:5]

            if score >= 80:
                score_color = "#16A34A"
                border_color = "#16A34A"
            elif score >= 60:
                score_color = "#B45309"
                border_color = "#FCD34D"
            else:
                score_color = "#DC2626"
                border_color = "#FECACA"

            st.markdown(f"""
            <div class='card' style='border-left:4px solid {border_color};margin-bottom:1rem'>
                <div style='display:flex;justify-content:space-between;align-items:flex-start'>
                    <div style='flex:1'>
                        <p style='font-weight:500;font-size:0.95rem;color:#1a1a2e;margin:0'>{job['title']}</p>
                        <p style='color:#6B7A99;font-size:0.82rem;margin:2px 0'>{job['company']} &middot; {job['location']}</p>
                        <p style='color:#9CA3AF;font-size:0.78rem;margin:0'>{job.get('salary','')}</p>
                    </div>
                    <div style='background:#F5F7FA;border-radius:8px;padding:6px 14px;text-align:center;margin-left:1rem'>
                        <p style='color:{score_color};font-weight:700;font-size:1.3rem;margin:0'>{score}%</p>
                        <p style='color:{score_color};font-size:0.68rem;margin:0'>match</p>
                    </div>
                </div>
            </div>
            """, unsafe_allow_html=True)

            if definite:
                pills = " ".join([f"<span class='pill-green'>{k}</span>" for k in definite])
                st.markdown(f"<div style='margin-bottom:4px'><span style='font-size:0.72rem;color:#6B7A99'>MATCHES: </span>{pills}</div>", unsafe_allow_html=True)
            if missing:
                pills = " ".join([f"<span class='pill-red'>{k}</span>" for k in missing])
                st.markdown(f"<div style='margin-bottom:8px'><span style='font-size:0.72rem;color:#6B7A99'>MISSING: </span>{pills}</div>", unsafe_allow_html=True)
            if applied:
                st.markdown("<p style='color:#16A34A;font-size:0.78rem'>✓ Applied</p>", unsafe_allow_html=True)

            col_a, col_b, col_c = st.columns([2, 1, 1])
            with col_a:
                st.markdown(f"<a href='{job['url']}' target='_blank' style='color:#1a4fba;font-size:0.85rem'>View on SEEK →</a>", unsafe_allow_html=True)
            with col_b:
                if not applied:
                    if st.button("Mark applied", key=f"apply_{job['job_id']}"):
                        mark_applied(job["job_id"])
                        st.rerun()
            with col_c:
                if st.button("Use in Arlo", key=f"use_{job['job_id']}"):
                    st.session_state.jd_text = job["description"]
                    st.session_state.company_name = job["company"]
                    st.session_state.role_name = job["title"]
                    st.session_state.company_info = ""
                    go_to(1)

            st.markdown("<hr class='arlo-divider'>", unsafe_allow_html=True)

    if st.button("← Back to application tool", use_container_width=True):
        go_to(1)


# ── Router ────────────────────────────────────────────────────────────────────
screen = st.session_state.screen
if screen == 1:
    screen_upload()
elif screen == 2:
    screen_match()
elif screen == 3:
    screen_resume()
elif screen == 4:
    screen_interview_prep()
elif screen == 5:
    screen_apply()
elif screen == 6:
    screen_daily_jobs()