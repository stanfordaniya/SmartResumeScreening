# -----------------------------------------------------
# Interview Question Generation
# Owners: Terrence Wesh, Ada Guo, James Sharman, Neal Valdez, Aniya Stanford
# -----------------------------------------------------
# IMPROVEMENTS MADE:
# 1) Fixed syntax/indentation/name errors from the original draft so Cell 4 runs.
# 2) Reused parsed resume structure from Cells 1–3 instead of depending only on raw resume text.
# 3) Reused Cell 3 helper style (_safe_text / _norm_text / _dedupe_preserve_order) for consistency.
# 4) Reduced repeated work by extracting resume signals once, then passing them through generation/validation/review.
# 5) Added keyword prioritization so questions focus on the most useful JD terms first.
# 6) Added section-aware prompts so questions are more specific to resume evidence.
# 7) Kept transparency by returning signals, flags, and reviewed output.
# -----------------------------------------------------

import re
from typing import Dict, List, Any, Optional


# -----------------------------------------------------
# Shared helpers
# CHANGED:
# - Added stable helpers so all teammates use the same normalization style.
# - This improves consistency with Cells 1–3 and avoids duplicated cleanup logic.
# -----------------------------------------------------
def _safe_text(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, list):
        return " ".join([str(x) for x in val if str(x).strip()]).strip()
    return str(val).strip()


def _norm_text(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def _dedupe_preserve_order(items: List[str]) -> List[str]:
    seen = set()
    out: List[str] = []
    for it in items or []:
        k = _norm_text(str(it))
        if not k or k in seen:
            continue
        seen.add(k)
        out.append(str(it).strip())
    return out


def _find_mentions(question: str, phrases: List[str]) -> List[str]:
    q = _norm_text(question)
    hits: List[str] = []
    for p in phrases or []:
        p_clean = _norm_text(p)
        if p_clean and p_clean in q:
            hits.append(p)
    return hits


def _clean_question_text(question: str) -> str:
    q = re.sub(r"\s+", " ", str(question or "")).strip()
    q = re.sub(r"\s+([?.!,])", r"\1", q)
    if q and q[-1] not in "?.!":
        q += "?"
    return q


# -----------------------------------------------------
# Terrence Wesh
# Draft question generation approach and structure
# CHANGED:
# - Fixed broken indentation, typos, invalid variable names, and invalid dict syntax.
# - Reworked extraction to support parsed resumes from Cell 1 instead of only plain text.
# - Added better skill and keyword extraction so generation is more targeted.
# -----------------------------------------------------

COMMON_SKILLS = [
    "Python", "Java", "JavaScript", "Machine Learning", "Data Analysis",
    "Cybersecurity", "Network Security", "Cloud", "Linux", "Apple",
    "Problem Solving", "HTML", "Teamwork", "Google", "Database", "SQL",
    "Operating Systems", "React", "Node", "API", "APIs", "Git", "GitHub",
    "Windows", "Azure", "AWS", "Docker", "Kubernetes", "Flask", "Django"
]

STOPWORDS = {
    "the", "for", "with", "this", "that", "and", "have", "will", "from", "into",
    "your", "our", "their", "they", "them", "you", "are", "was", "were", "be",
    "to", "of", "in", "on", "a", "an", "or", "as", "by", "is", "it", "at"
}


def _resume_blob_from_parsed(parsed_resume: Dict[str, Any]) -> str:
    # IMPROVED:
    # - Uses the parsed resume sections from Cell 1 directly.
    # - More reliable than relying only on raw_text.
    return " ".join([
        _safe_text(parsed_resume.get("skills", "")),
        _safe_text(parsed_resume.get("work_experience", "")),
        _safe_text(parsed_resume.get("projects", "")),
        _safe_text(parsed_resume.get("education", "")),
        _safe_text(parsed_resume.get("relevant_coursework", "")),
        _safe_text(parsed_resume.get("raw_text", "")),
    ]).strip()


def extract_resume_skills(resume_text: str) -> List[str]:
    """
    Extract likely skills from resume text using a controlled skill bank.
    """
    text = _norm_text(resume_text)
    found_skills: List[str] = []

    # CHANGED:
    # - Fixed case handling bug from original code.
    # - Standardized comparison so skill detection actually works.
    for skill in COMMON_SKILLS:
        if _norm_text(skill) in text:
            found_skills.append(skill)

    return _dedupe_preserve_order(found_skills)


def extract_resume_skills_from_parsed(parsed_resume: Dict[str, Any]) -> List[str]:
    """
    Prefer parsed skills from Cell 1.
    Fall back to text scan if needed.
    """
    # IMPROVED:
    # - Reuses structured parsing from Cell 1 before scanning the full text.
    parsed_skills = parsed_resume.get("skills", [])
    parsed_skill_list: List[str] = []

    if isinstance(parsed_skills, list):
        parsed_skill_list = [str(x).strip() for x in parsed_skills if str(x).strip()]
    elif isinstance(parsed_skills, str) and parsed_skills.strip():
        parsed_skill_list = [s.strip() for s in parsed_skills.split(",") if s.strip()]

    parsed_skill_list = _dedupe_preserve_order(parsed_skill_list)

    if parsed_skill_list:
        return parsed_skill_list[:15]

    return extract_resume_skills(_resume_blob_from_parsed(parsed_resume))[:15]


def extract_job_keywords(job_description: str, max_keywords: int = 12) -> List[str]:
    """
    Extract priority keywords from the job description.
    """
    jd = _norm_text(job_description)

    # CHANGED:
    # - Original version returned random single words with weak filtering.
    # - This version first looks for known skills, then falls back to cleaned words.
    matched_skills = [skill for skill in COMMON_SKILLS if _norm_text(skill) in jd]

    words = re.findall(r"\b[a-zA-Z][a-zA-Z+\-#\.]{1,}\b", job_description or "")
    words = [w.strip() for w in words if _norm_text(w) not in STOPWORDS]

    combined = _dedupe_preserve_order(matched_skills + words)

    # IMPROVED:
    # - Limits count so generation stays efficient and readable.
    return combined[:max_keywords]


def build_question_framework(parsed_resume: Dict[str, Any], job_description: str) -> Dict[str, Any]:
    """
    Extracts reusable signals before question generation.
    """
    resume_text = _resume_blob_from_parsed(parsed_resume)
    resume_skills = extract_resume_skills_from_parsed(parsed_resume)
    job_keywords = extract_job_keywords(job_description)

    strengths = []
    for section in ["skills", "work_experience", "projects", "education", "relevant_coursework"]:
        if _safe_text(parsed_resume.get(section, "")):
            strengths.append(section)

    return {
        "resume_text": resume_text,
        "resume_skills": resume_skills,
        "job_keywords": job_keywords,
        "candidate_name": parsed_resume.get("full_name", "") or "Candidate",
        "strength_sections": strengths,
    }


# -----------------------------------------------------
# Ada Guo
# Implement interview question generation logic
# CHANGED:
# - Now uses the framework built above instead of recomputing extraction repeatedly.
# - Added section-aware technical and skill questions for better relevance.
# - Limits output volume to keep recruiter readability high.
# -----------------------------------------------------
def generate_interview_questions(parsed_resume: Dict[str, Any], job_description: str) -> Dict[str, Any]:
    """
    Generate interview questions from parsed resume signals and JD signals.
    """
    framework = build_question_framework(parsed_resume, job_description)
    resume_skills = framework["resume_skills"]
    job_keywords = framework["job_keywords"]
    strengths = framework["strength_sections"]

    question_structure = {
        "technical_questions": [],
        "non_technical_questions": [],
        "general_questions": [],
        "skill_questions": [],
        "keyword_questions": job_keywords,
        "other_questions": []
    }

    # IMPROVED:
    # - Prefer a few strong technical questions instead of too many repetitive ones.
    for keyword in job_keywords[:5]:
        question_structure["technical_questions"].append(
            f"Tell me about your experience with {keyword} and where you applied it."
        )

    # IMPROVED:
    # - Uses actual resume skills if available, which is better than only JD-driven questioning.
    for skill in resume_skills[:5]:
        question_structure["skill_questions"].append(
            f"Can you describe how you used {skill} in a project or work setting?"
        )

    # IMPROVED:
    # - Add targeted follow-up questions based on the sections present in the resume.
    if "projects" in strengths:
        question_structure["technical_questions"].append(
            "Which project best shows your technical ability, and what was your specific contribution?"
        )

    if "work_experience" in strengths:
        question_structure["technical_questions"].append(
            "Which past role is most relevant to this position, and what results did you produce there?"
        )

    if "education" in strengths or "relevant_coursework" in strengths:
        question_structure["general_questions"].append(
            "Which part of your academic background prepared you most for this role?"
        )

    question_structure["non_technical_questions"].append(
        "Tell me about a time you worked with others to solve a difficult problem."
    )
    question_structure["non_technical_questions"].append(
        "How do you handle setbacks or changes during a project?"
    )

    question_structure["general_questions"].append(
        "Can you briefly walk me through your background?"
    )
    question_structure["general_questions"].append(
        "What interests you most about this position?"
    )

    question_structure["other_questions"].append(
        "What are your career goals over the next few years?"
    )
    question_structure["other_questions"].append(
        "What motivates you to keep learning new technologies?"
    )

    # CHANGED:
    # - Dedupe once here so later validation has less cleanup work.
    for key in question_structure:
        if isinstance(question_structure[key], list):
            question_structure[key] = _dedupe_preserve_order(question_structure[key])

    return question_structure


# -----------------------------------------------------
# James Sharman
# Validate questions align with resume and job description content
# CHANGED:
# - Now works from parsed resume + prebuilt framework.
# - Avoids re-extracting the same signals multiple times.
# - Keeps validation transparent with flags and removed question lists.
# -----------------------------------------------------
def validate_question_alignment(
    question_structure: Dict[str, Any],
    parsed_resume: Dict[str, Any],
    job_description: str,
    min_technical: int = 3,
    min_skill: int = 2
) -> Dict[str, Any]:
    """
    Validates and filters generated questions.
    """
    framework = build_question_framework(parsed_resume, job_description)
    resume_skills = _dedupe_preserve_order(framework["resume_skills"])
    job_keywords = _dedupe_preserve_order(framework["job_keywords"])

    technical = _dedupe_preserve_order(question_structure.get("technical_questions", []) or [])
    skill_qs = _dedupe_preserve_order(question_structure.get("skill_questions", []) or [])
    nontech = _dedupe_preserve_order(question_structure.get("non_technical_questions", []) or [])
    general = _dedupe_preserve_order(question_structure.get("general_questions", []) or [])
    other = _dedupe_preserve_order(question_structure.get("other_questions", []) or [])

    removed: Dict[str, List[str]] = {
        "technical_questions": [],
        "skill_questions": [],
        "other_questions": [],
    }
    flags: List[str] = []

    technical_valid: List[str] = []
    for q in technical:
        hits = _find_mentions(q, job_keywords)
        # IMPROVED:
        # - Keep section-aware technical questions if they are tied to work/projects even without exact keyword mention.
        generic_allowed = any(term in _norm_text(q) for term in ["project", "role", "work", "contribution"])
        if hits or generic_allowed:
            technical_valid.append(_clean_question_text(q))
        else:
            removed["technical_questions"].append(q)

    skill_valid: List[str] = []
    for q in skill_qs:
        hits = _find_mentions(q, resume_skills)
        if hits:
            skill_valid.append(_clean_question_text(q))
        else:
            removed["skill_questions"].append(q)

    other_valid: List[str] = []
    for q in other:
        other_valid.append(_clean_question_text(q))
        hits_sk = _find_mentions(q, resume_skills)
        hits_kw = _find_mentions(q, job_keywords)
        if not hits_sk and not hits_kw:
            flags.append(f"Other question not tied to resume/JD: '{q}'")

    if len(technical_valid) < int(min_technical):
        flags.append(
            f"Only {len(technical_valid)} technical questions matched job signals "
            f"(min suggested={min_technical})."
        )

    if len(skill_valid) < int(min_skill):
        flags.append(
            f"Only {len(skill_valid)} skill questions matched resume skills "
            f"(min suggested={min_skill})."
        )

    validated_questions = {
        "technical_questions": technical_valid,
        "non_technical_questions": [_clean_question_text(q) for q in nontech],
        "general_questions": [_clean_question_text(q) for q in general],
        "skill_questions": skill_valid,
        "keyword_questions": job_keywords,
        "other_questions": other_valid,
    }

    report = {
        "resume_skills": resume_skills,
        "job_keywords": job_keywords,
        "removed_questions": removed,
        "flags": flags,
        "counts": {
            "technical_questions": len(technical_valid),
            "skill_questions": len(skill_valid),
            "non_technical_questions": len(nontech),
            "general_questions": len(general),
            "other_questions": len(other_valid),
        }
    }

    return {
        "validated_questions": validated_questions,
        "validation_report": report
    }


# -----------------------------------------------------
# Neal Valdez
# Test question quality across multiple candidates and roles
# CHANGED:
# - Uses parsed resumes directly instead of rebuilding from plain text each time.
# - Avoids duplicate extraction work because generation/validation now share framework logic.
# -----------------------------------------------------
def run_question_quality_tests(parsed_resumes: List[Dict[str, Any]], job_descriptions: List[str]) -> None:
    print("\n" + "=" * 90)
    print("Interview Question Quality Test Suite")
    print("=" * 90)

    if not parsed_resumes:
        print("No resumes provided for testing.")
        return

    if not job_descriptions:
        print("No job descriptions provided for testing.")
        return

    for jd_index, jd in enumerate(job_descriptions, start=1):
        print("\n" + "-" * 90)
        print(f"Job Description Test #{jd_index}")
        print("-" * 90)

        for r_index, resume in enumerate(parsed_resumes, start=1):
            name = resume.get("full_name", f"Candidate_{r_index}")

            questions = generate_interview_questions(resume, jd)
            validation = validate_question_alignment(questions, resume, jd)

            validated = validation["validated_questions"]
            report = validation["validation_report"]

            print("\nCandidate:", name)
            print("Technical Questions:", len(validated.get("technical_questions", [])))
            print("Skill Questions:", len(validated.get("skill_questions", [])))
            print("General Questions:", len(validated.get("general_questions", [])))
            print("Non-Technical Questions:", len(validated.get("non_technical_questions", [])))

            if report["flags"]:
                print("Flags:", ", ".join(report["flags"]))
            else:
                print("Flags: None")

            print("Detected Resume Skills:", report["resume_skills"][:5])
            print("Detected Job Keywords:", report["job_keywords"][:5])

    print("\n" + "=" * 90)
    print("Interview Question Quality Testing Complete")
    print("=" * 90)


# -----------------------------------------------------
# Aniya Stanford
# Review for clarity, usefulness, and recruiter readability
# CHANGED:
# - Keeps final recruiter-facing list short, clean, and deduped.
# - Works on validated output instead of raw output, so recruiter sees better questions only.
# -----------------------------------------------------
def _resume_candidate_name(parsed_resume: Dict[str, Any]) -> str:
    return (parsed_resume.get("full_name", "") or "Candidate").strip()


def _resume_strengths(parsed_resume: Dict[str, Any]) -> List[str]:
    strengths: List[str] = []
    for key in ["skills", "work_experience", "projects", "education", "relevant_coursework"]:
        if _safe_text(parsed_resume.get(key, "")):
            strengths.append(key)
    return strengths


def _make_readability_label(question: str) -> str:
    q = _clean_question_text(question)
    word_count = len(q.split())
    if word_count <= 18:
        return "clear"
    if word_count <= 28:
        return "moderate"
    return "long"


def _rewrite_question_for_recruiter_readability(question: str) -> str:
    q = _clean_question_text(question)

    replacements = [
        (r"Tell me about your experience with (.+?) and where you applied it\?", r"Tell me about your experience with \1."),
        (r"Can you describe how you used (.+?) in a project or work setting\?", r"Can you describe how you used \1 in a project or work setting?"),
        (r"Can you briefly walk me through your background\?", r"Can you briefly walk me through your background?"),
        (r"What interests you most about this position\?", r"What interests you most about this position?"),
        (r"What are your career goals over the next few years\?", r"What are your career goals over the next few years?"),
        (r"What motivates you to keep learning new technologies\?", r"What motivates you to keep learning new technologies?"),
    ]

    for pattern, replacement in replacements:
        if re.fullmatch(pattern, q, flags=re.IGNORECASE):
            q = re.sub(pattern, replacement, q, flags=re.IGNORECASE)
            break

    return _clean_question_text(q)


def review_questions_for_recruiter_use(
    question_structure: Dict[str, Any],
    parsed_resume: Optional[Dict[str, Any]] = None,
    max_technical: int = 5,
    max_skill: int = 4,
    max_general: int = 2,
    max_non_technical: int = 2,
    max_other: int = 2,
) -> Dict[str, Any]:
    parsed_resume = parsed_resume or {}
    candidate_name = _resume_candidate_name(parsed_resume)
    strengths = _resume_strengths(parsed_resume)

    cleaned = {
        "technical_questions": [],
        "skill_questions": [],
        "general_questions": [],
        "non_technical_questions": [],
        "other_questions": [],
        "keyword_questions": _dedupe_preserve_order(question_structure.get("keyword_questions", []) or []),
    }

    limits = {
        "technical_questions": max_technical,
        "skill_questions": max_skill,
        "general_questions": max_general,
        "non_technical_questions": max_non_technical,
        "other_questions": max_other,
    }

    review_notes: List[str] = []

    for category, limit in limits.items():
        original_items = question_structure.get(category, []) or []
        seen = set()

        for q in original_items:
            revised = _rewrite_question_for_recruiter_readability(q)
            norm = _norm_text(revised)

            if not norm or norm in seen:
                continue

            seen.add(norm)
            cleaned[category].append(revised)

            if len(cleaned[category]) >= limit:
                break

        if len(original_items) > limit:
            review_notes.append(
                f"{category} trimmed from {len(original_items)} to {len(cleaned[category])} for readability."
            )

    if strengths:
        review_notes.append(f"{candidate_name} has usable content in: {', '.join(strengths)}.")
    else:
        review_notes.append(f"{candidate_name} has limited parsed content, so questions may stay more general.")

    readability_report = {}
    for category in ["technical_questions", "skill_questions", "general_questions", "non_technical_questions", "other_questions"]:
        readability_report[category] = [
            {
                "question": q,
                "readability": _make_readability_label(q),
                "word_count": len(q.split())
            }
            for q in cleaned[category]
        ]

    return {
        "candidate_name": candidate_name,
        "reviewed_questions": cleaned,
        "review_notes": review_notes,
        "readability_report": readability_report,
    }


# -----------------------------------------------------
# End-to-end helper
# CHANGED:
# - One clean pipeline:
#   parsed resume -> generate -> validate -> recruiter review
# - This matches the style used in Cells 1–3 where each stage feeds the next.
# -----------------------------------------------------
def generate_recruiter_ready_questions(parsed_resume: Dict[str, Any], job_description: str) -> Dict[str, Any]:
    raw_questions = generate_interview_questions(parsed_resume, job_description)
    validated = validate_question_alignment(raw_questions, parsed_resume, job_description)
    reviewed = review_questions_for_recruiter_use(
        validated["validated_questions"],
        parsed_resume=parsed_resume
    )

    return {
        "candidate_name": reviewed["candidate_name"],
        "reviewed_questions": reviewed["reviewed_questions"],
        "review_notes": reviewed["review_notes"],
        "readability_report": reviewed["readability_report"],
        "validation_report": validated["validation_report"],
    }


# -----------------------------------------------------
# OPTIONAL BATCH RUNNER
# IMPROVED:
# - Efficient for a full recruiter workflow after ranking from Cell 3.
# - Generates recruiter-ready questions for many candidates without rewriting logic each time.
# -----------------------------------------------------
def generate_questions_for_ranked_candidates(
    ranked_candidates: List[Dict[str, Any]],
    parsed_resumes: List[Dict[str, Any]],
    job_description: str,
    top_n: int = 5
) -> List[Dict[str, Any]]:
    parsed_lookup = {}
    for resume in parsed_resumes:
        email = (resume.get("email", "") or "").strip().lower()
        name = (resume.get("full_name", "") or "").strip().lower()
        key = email if email else name
        if key:
            parsed_lookup[key] = resume

    outputs: List[Dict[str, Any]] = []

    for row in ranked_candidates[:top_n]:
        email = (row.get("email", "") or "").strip().lower()
        name = (row.get("full_name", "") or "").strip().lower()
        key = email if email else name

        parsed_resume = parsed_lookup.get(key)
        if not parsed_resume:
            continue

        outputs.append(generate_recruiter_ready_questions(parsed_resume, job_description))

    return outputs