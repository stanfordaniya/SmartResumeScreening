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


SECTION_HEADERS = {
    "education": [
        r"education",
        r"academic background",
        r"academics",
    ],
    "work_experience": [
        r"work experience",
        r"professional experience",
        r"employment",
        r"experience",
        r"relevant experience",
        r"related experience",
        r"professional background",
        r"work history",
    ],
    "projects": [
        r"projects",
        r"project experience",
        r"selected projects",
    ],
    "leadership": [
        r"leadership",
        r"leadership\s*&\s*activities",
        r"leadership\s+and\s+activities",
        r"activities",
        r"involvement",
    ],
    "skills": [
        r"skills",
        r"technical skills",
        r"core competencies",
        r"competencies",
        r"skills\s*&\s*interests",
        r"skills\s+and\s+interests",
    ],
    "relevant_coursework": [
        r"relevant coursework",
        r"selected coursework",
        r"coursework",
    ],
    "certifications": [
        r"certifications",
        r"licenses",
        r"certifications\s*&\s*licenses",
    ],
    "summary": [
        r"summary",
        r"professional summary",
        r"objective",
    ],
    "awards": [
        r"awards",
        r"honors",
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


def extract_full_name(text: str) -> str:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return lines[0][:80] if lines else ""


def extract_education(text: str) -> List[str]:
    return _extract_section(text, "education", max_lines=14)


def extract_work_experience(text: str) -> List[str]:
    return _extract_section(text, "work_experience", max_lines=24)


def extract_projects(text: str) -> List[str]:
    return _extract_section(text, "projects", max_lines=22)


def extract_skills(text: str) -> List[str]:
    skills_block = _extract_section(text, "skills", max_lines=20)
    if not skills_block:
        return []

    combined = " ".join(skills_block)
    tech_match = re.search(r"\btechnical\s*:\s*(.+)", combined, flags=re.IGNORECASE)
    if tech_match:
        tech_part = tech_match.group(1)
        tech_part = re.split(r"\binterests\s*:\s*", tech_part, maxsplit=1, flags=re.IGNORECASE)[0]
        items = [s.strip() for s in tech_part.split(",") if s.strip()]
        return items[:40]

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