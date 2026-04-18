import pdfplumber
import re
import json


def extract_text_from_pdf(uploaded_file) -> str:
    text = ""
    with pdfplumber.open(uploaded_file) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text()
            if page_text:
                text += page_text + "\n"
    return clean_text(text)


def clean_text(text: str) -> str:
    text = re.sub(r'\n{3,}', '\n\n', text)
    text = re.sub(r' {2,}', ' ', text)
    return text.strip()


def truncate_text(text: str, max_chars: int = 3000) -> str:
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + "..."


def extract_sections(text: str) -> dict:
    section_headers = [
        "experience", "work experience", "employment", "professional experience",
        "education", "qualifications", "skills", "technical skills",
        "core competencies", "projects", "key projects", "summary",
        "profile", "objective", "certifications", "achievements", "awards"
    ]
    lines = text.split('\n')
    sections = {}
    current_section = "summary"
    current_lines = []

    for line in lines:
        stripped = line.strip().lower()
        matched = False
        for header in section_headers:
            if stripped == header or stripped.startswith(header + ":"):
                if current_lines:
                    sections[current_section] = '\n'.join(current_lines).strip()
                current_section = header.split()[0]
                current_lines = []
                matched = True
                break
        if not matched:
            current_lines.append(line)

    if current_lines:
        sections[current_section] = '\n'.join(current_lines).strip()

    if len(sections) <= 1:
        sections = {"full": text}

    return sections


def extract_roles_and_bullets(text: str) -> list:
    raw_lines = [l.strip() for l in text.split('\n') if l.strip()]

    action_verbs = {
        "applied", "maintained", "documented", "evaluated", "developed",
        "wrote", "conducted", "incorporated", "collaborated", "directed",
        "built", "designed", "created", "managed", "led", "analysed",
        "analyzed", "implemented", "delivered", "supported", "automated",
        "mapped", "identified", "translated", "tracked", "improved",
        "reduced", "increased", "generated", "produced", "migrated",
        "engineered", "diagnosed", "recovered", "launched", "spearheaded",
        "coordinated", "restructured", "streamlined", "overhauled",
        "trained", "presented", "contributed", "directed", "transformed",
        "incorporated", "prepared"
    }

    date_pattern = re.compile(
        r'\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|'
        r'january|february|march|april|june|july|august|september|'
        r'october|november|december|\d{4}|present)\b',
        re.IGNORECASE
    )

    def starts_new_bullet(line: str) -> bool:
        """Returns True if this line starts a new bullet point."""
        first_word = line.split()[0].lower().rstrip('.,') if line.split() else ''
        return first_word in action_verbs

    def is_role_header(line: str) -> bool:
        if len(line) > 100:
            return False
        first_word = line.split()[0].lower().rstrip('.,') if line.split() else ''
        if first_word in action_verbs:
            return False
        if date_pattern.search(line):
            return True
        if len(line) < 70 and not line.endswith('.') and sum(1 for w in line.split() if w and w[0].isupper()) >= 2:
            return True
        return False

    # Step 1: merge continuation lines into complete bullets
    merged_lines = []
    for line in raw_lines:
        if not merged_lines:
            merged_lines.append(line)
            continue

        is_header = is_role_header(line)
        is_new_bullet = starts_new_bullet(line)
        prev_ends_complete = merged_lines[-1].endswith(('.', ')'))

        if is_header or is_new_bullet:
            # Definitely a new item
            merged_lines.append(line)
        elif not prev_ends_complete and not is_role_header(merged_lines[-1]) and len(line) < 120:
            # Looks like a continuation of the previous line
            merged_lines[-1] = merged_lines[-1] + ' ' + line
        else:
            merged_lines.append(line)

    # Step 2: parse merged lines into roles and bullets
    roles = []
    current_role = None
    current_bullets = []

    for line in merged_lines:
        if is_role_header(line):
            if current_role is not None:
                roles.append({"role": current_role, "bullets": current_bullets})
            current_role = line
            current_bullets = []
        else:
            if len(line) > 40:
                current_bullets.append(line)

    if current_role is not None:
        roles.append({"role": current_role, "bullets": current_bullets})

    if not roles:
        bullets = [l for l in merged_lines if len(l) > 40]
        roles = [{"role": "Experience", "bullets": bullets}]

    return roles