from rapidfuzz import fuzz


# ─────────────────────────────────────────────────────────────
# CORE SCORING MODEL (FIXED)
# ─────────────────────────────────────────────────────────────

def compute_match_score(definite, inferred, missing):
    """
    Stable weighted scoring model.

    FIXES:
    - removes score compression
    - introduces stronger signal separation
    - adds missing penalty
    - avoids total-normalization distortion
    """

    d = len(definite)
    i = len(inferred)
    m = len(missing)

    # if no data, return 0
    if (d + i + m) == 0:
        return 0

    # ── WEIGHTS (tuned for ranking stability) ──
    DEF_WEIGHT = 6.0
    INF_WEIGHT = 3.0
    MISS_PENALTY = 2.5

    raw_score = (d * DEF_WEIGHT) + (i * INF_WEIGHT) - (m * MISS_PENALTY)

    # normalize into bounded range (0–100)
    max_possible = (d + i + m) * DEF_WEIGHT

    score = (raw_score / max_possible) * 100

    # clamp
    score = max(0, min(100, score))

    return round(score, 1)


# ─────────────────────────────────────────────────────────────
# MAIN MATCH FUNCTION
# ─────────────────────────────────────────────────────────────

def match_keywords(resume_signals: dict, jd_requirements: dict, ai_match_result: dict = None) -> dict:

    # ─────────────────────────────
    # AI PATH (PRIMARY)
    # ─────────────────────────────
    if ai_match_result:
        definite = ai_match_result.get("definite", [])
        inferred = ai_match_result.get("inferred", [])
        missing = ai_match_result.get("missing", [])

        score = compute_match_score(definite, inferred, missing)

        jd_keywords = []
        for key in ["skills", "tools", "methods", "concepts", "domains", "capabilities"]:
            jd_keywords.extend(jd_requirements.get(key, []))

        return {
            "definite": definite,
            "inferred": inferred,
            "missing": missing,
            "score": score,
            "jd_keywords": jd_keywords
        }

    # ─────────────────────────────
    # FALLBACK PATH (FIXED FUZZY LOGIC)
    # ─────────────────────────────

    resume_keywords = []
    for key in ["languages", "tools", "methods", "capabilities", "domains"]:
        resume_keywords.extend(resume_signals.get("skills", {}).get(key, []))

    for exp in resume_signals.get("experience", []):
        resume_keywords.extend(exp.get("tools", []))

    jd_keywords = []
    for key in ["skills", "tools", "methods", "concepts", "domains", "capabilities"]:
        jd_keywords.extend(jd_requirements.get(key, []))

    resume_lower = [r.lower() for r in resume_keywords]

    definite = []
    inferred = []
    missing = []

    for kw in jd_keywords:
        kw_lower = kw.lower()

        # strong match
        if any(fuzz.ratio(kw_lower, r) >= 90 for r in resume_lower):
            definite.append(kw)

        # weak semantic match
        elif any(fuzz.partial_ratio(kw_lower, r) >= 85 for r in resume_lower):
            inferred.append(kw)

        else:
            missing.append(kw)

    score = compute_match_score(definite, inferred, missing)

    return {
        "definite": definite,
        "inferred": inferred,
        "missing": missing,
        "score": score,
        "jd_keywords": jd_keywords
    }


# ─────────────────────────────────────────────────────────────
# BULLET TAGGING (UNCHANGED BUT CLEANED)
# ─────────────────────────────────────────────────────────────

def tag_bullets_with_keywords(roles: list, jd_keywords: list) -> list:

    tagged_roles = []

    for role in roles:
        tagged_bullets = []

        for bullet in role["bullets"]:
            bullet_lower = bullet.lower()

            hits = [
                kw for kw in jd_keywords
                if kw.lower() in bullet_lower
            ]

            tagged_bullets.append({
                "text": bullet,
                "keyword_hits": list(set(hits))
            })

        tagged_roles.append({
            "role": role["role"],
            "bullets": tagged_bullets
        })

    return tagged_roles