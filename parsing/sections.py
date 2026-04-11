# -----------------------------------------------------
# Resume Integration and PDF Parsing
# Owners: Neal Valdez, Terrence Wesh, James Sharman, Ada Guo, Aniya Stanford
# -----------------------------------------------------
# Terrence Wesh:
# - Resume edge-case awareness (multi-page/formatting)
# Aniya Stanford:
# - Section header mapping updates and lightweight section-based extractors
# - Added "Relevant Experience" / "Related Experience" to prevent misclassification
# -----------------------------------------------------

import re
from typing import List

#James added more section_header terms for more accuracy 4/8/2026
SECTION_HEADERS = {
    "education": [
        r"education",
        r"academic background",
        r"academics",
        r"educational background",
        r"academic history",
        r"education\s*&\s*training",
        r"education\s+and\s+training",
    ],
    "work_experience": [
        r"work experience",
        r"professional experience",
        r"employment",
        r"relevant experience",
        r"related experience",
        r"professional background",
        r"work history",
        r"employment history",
        r"career history",
        r"professional history",
        r"career experience",
        r"work background",
        r"military experience",
    ],
    "projects": [
        r"projects",
        r"project experience",
        r"selected projects",
        r"professional accomplishments",
        r"project highlights",
        r"academic projects",
        r"personal projects",
        r"project work",
    ],
    "leadership": [
        r"leadership",
        r"leadership\s*&\s*activities",
        r"leadership\s+and\s+activities",
        r"activities",
        r"involvement",
        r"professional affiliations",
        r"professional affiliation",
        r"affiliations",
        r"campus involvement",
        r"extracurricular activities",
    ],
    "skills": [
        r"skills",
        r"technical skills",
        r"core competencies",
        r"competencies",
        r"skills\s*&\s*interests",
        r"skills\s+and\s+interests",
        r"computer skills",
        r"technical proficiencies",
        r"technical competencies",
        r"key skills",
        r"areas of expertise",
        r"technologies",
        r"tools",
        r"technical toolkit",
        r"software",
        r"software skills",
    ],
    "relevant_coursework": [
        r"relevant coursework",
        r"selected coursework",
        r"coursework",
        r"related coursework",
    ],
    "certifications": [
        r"certifications",
        r"licenses",
        r"certifications\s*&\s*licenses",
        r"certifications\s+and\s+licenses",
        r"professional certifications",
        r"certificates",
        r"licenses\s*&\s*certifications",
        r"licenses\s+and\s+certifications",
        r"credentials",
    ],
    "summary": [
        r"summary",
        r"professional summary",
        r"objective",
        r"highlights of qualifications",
        r"summary of qualifications",
        r"profile",
        r"professional profile",
        r"career summary",
        r"professional overview",
        r"qualifications summary",
    ],
    "awards": [
        r"awards",
        r"honors",
        r"achievements",
    ],
}

SECTION_ORDER = [
    "summary",
    "education",
    "work_experience",
    "projects",
    "leadership",
    "skills",
    "relevant_coursework",
    "certifications",
    "awards",
]


def _normalize_line(line: str) -> str:
    return re.sub(r"\s+", " ", line.strip())


def _cleanup_header_candidate(line: str) -> str:
    ln = _normalize_line(line).lower()
    ln = re.sub(r"[\t•·]+", " ", ln).strip()
    ln = re.sub(r"\s*[:\-–—]+\s*$", "", ln).strip()
    return ln


def _is_header(line: str, header_patterns: List[str]) -> bool:
    ln = _cleanup_header_candidate(line)
    if not ln:
        return False

    if len(ln) > 45:
        return False

    for pat in header_patterns:
        if re.fullmatch(pat, ln, flags=re.IGNORECASE):
            return True
        if re.match(rf"^{pat}\b", ln, flags=re.IGNORECASE):
            return True

    return False


def _find_next_section_start(lines: List[str], start_idx: int) -> int:
    for j in range(start_idx, len(lines)):
        if not _normalize_line(lines[j]):
            continue
        for key in SECTION_ORDER:
            if key in SECTION_HEADERS and _is_header(lines[j], SECTION_HEADERS[key]):
                return j
    return len(lines)


def _extract_section(text: str, section_key: str, max_lines: int = 18) -> List[str]:
    lines = text.splitlines()
    patterns = SECTION_HEADERS[section_key]

    start = -1
    for i, ln in enumerate(lines):
        if _is_header(ln, patterns):
            start = i + 1
            break

    if start == -1:
        return []

    end = _find_next_section_start(lines, start)

    chunk = [_normalize_line(l) for l in lines[start:end] if _normalize_line(l)]
    chunk = chunk[:max_lines]

    filtered: List[str] = []
    for l in chunk:
        is_any_header = False
        for k in SECTION_ORDER:
            if k in SECTION_HEADERS and _is_header(l, SECTION_HEADERS[k]):
                is_any_header = True
                break
        if not is_any_header:
            filtered.append(l)
    chunk = filtered

    cleaned: List[str] = []
    for l in chunk:
        if re.fullmatch(r"[-•·]+", l):
            continue
        cleaned.append(l)

    return cleaned


# -----------------------------------------------------
# Aniya Stanford
# Basic parsing helpers (kept lightweight)
# -----------------------------------------------------
def extract_email(text: str) -> str:
    m = re.search(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", text, re.IGNORECASE)
    return m.group(0) if m else ""


def extract_phone_number(text: str) -> str:
    m = re.search(r"(\+?1[\s\-\.]?)?\(?\d{3}\)?[\s\-\.]?\d{3}[\s\-\.]?\d{4}", text)
    return m.group(0) if m else ""

#James updated for for more accurate matching
def extract_full_name(text: str) -> str:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]

    extra_non_name_phrases = {
        "dear job seeker",
        "resume builder",
        "cover letter builder",
        "how to write a resume",
        "how to write a cover letter",
        "resume samples by industry",
        "cover letter examples by industry",
        "curriculum vitae",
        "contact information",
    }

    obvious_non_name_words = {
        "resume", "summary", "profile", "objective", "education",
        "experience", "skills", "projects", "certifications",
        "qualifications", "employment", "history", "references",
        "technical", "additional", "professional", "relevant",
        "community", "involvement", "systems", "keywords",
        "coursework", "leadership", "activities", "awards", "honors"
    }

    best_name = ""
    best_score = float("-inf")

    for i, ln in enumerate(lines[:20]):
        lower_ln = ln.lower()

        if "@" in ln:
            continue
        if "||" in ln or "[TABLE]" in ln:
            continue
        if any(phrase in lower_ln for phrase in extra_non_name_phrases):
            continue

        cleaned = re.sub(
            r"\b(MBA|CPA|PMP|PHD|PH\.D\.|M\.S\.|B\.S\.|BBA|B\.B\.A\.|BA|B\.A\.|BS|B\.S\.|MSC|BSC)\b\.?",
            "",
            ln,
            flags=re.IGNORECASE
        ).strip(" ,|-")

        cleaned = re.sub(r"\s{2,}", " ", cleaned)

        if not cleaned:
            continue

        words = re.findall(r"[A-Za-z][A-Za-z'.-]*", cleaned)

        if not (1 <= len(words) <= 5):
            continue

        score = 0

        # Earlier lines more likely to be name
        score += max(0, 30 - i * 2)

        # Good signals
        if all(word[0].isupper() for word in words):
            score += 20

        if cleaned.isupper():
            score += 8

        if any("-" in word or "'" in word for word in words):
            score += 2

        # Bad signals
        if ":" in cleaned:
            score -= 20

        if re.search(r"\d", cleaned):
            score -= 25

        if re.search(r"(\+?1[\s\-\.]?)?\(?\d{3}\)?[\s\-\.]?\d{3}[\s\-\.]?\d{4}", cleaned):
            score -= 25

        if re.fullmatch(r"[A-Za-z .'-]+,\s*[A-Z]{2}", cleaned):
            score -= 20

        if any(_is_header(cleaned, patterns) for patterns in SECTION_HEADERS.values()):
            score -= 40

        if any(word.lower() in obvious_non_name_words for word in words):
            score -= 25

        if len(cleaned) > 40:
            score -= 10

        if score > best_score:
            best_score = score
            best_name = cleaned[:80]

    return best_name if best_score >= 15 else ""

#Update to the following sections to increase lines of returned content
def extract_education(text: str) -> List[str]:
    return _extract_section(text, "education", max_lines=18)


def extract_work_experience(text: str) -> List[str]:
    return _extract_section(text, "work_experience", max_lines=30)


def extract_projects(text: str) -> List[str]:
    return _extract_section(text, "projects", max_lines=28)

#James improved section (4/8/2026): expand the label matching slightly and allow additional delimiters such as semicolons, pipes, and bullets.
def extract_skills(text: str) -> List[str]:
    skills_block = _extract_section(text, "skills", max_lines=20)
    if not skills_block:
        return []

    combined = " ".join(skills_block)

    tech_match = re.search(
        r"\b(?:technical|skills?|computer skills|technical skills|technical proficiencies)\s*:\s*(.+)",
        combined,
        flags=re.IGNORECASE
    )
    if tech_match:
        tech_part = tech_match.group(1)
        tech_part = re.split(r"\binterests?\s*:\s*", tech_part, maxsplit=1, flags=re.IGNORECASE)[0]
        items = [s.strip(" :-") for s in re.split(r"[,;|•]", tech_part) if s.strip()]
        return items[:40]

    fallback_items = [s.strip(" :-") for s in re.split(r"[,;|•]", combined) if s.strip()]
    if len(fallback_items) > 1:
        return fallback_items[:20]

    return skills_block


def extract_relevant_coursework(text: str) -> List[str]:
    lines = [_normalize_line(l) for l in text.splitlines() if _normalize_line(l)]

    for i, ln in enumerate(lines):
        if re.search(r"\brelevant coursework\b", ln, re.IGNORECASE):
            collected = ""

            if ":" in ln:
                collected = ln.split(":", 1)[1].strip()
                collected = " ".join([collected] + lines[i + 1:i + 3]).strip()
            else:
                collected = " ".join(lines[i + 1:i + 4]).strip()

            stop_words = [
                "experience", "projects", "skills", "leadership", "activities",
                "education", "certifications", "awards", "honors", "summary", "objective"
            ]
            for w in stop_words:
                collected = re.split(rf"\b{w}\b", collected, maxsplit=1, flags=re.IGNORECASE)[0].strip()

            collected = re.sub(r"\s+", " ", collected).strip()

            courses = [c.strip() for c in collected.split(",") if c.strip()]
            courses = [re.sub(r"[;:\-–—]+$", "", c).strip() for c in courses]

            return courses[:40]

    return []