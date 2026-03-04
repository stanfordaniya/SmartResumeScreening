# -----------------------------------------------------
# Candidate Ranking Logic
# Owners: Terrence Wesh, Ada Guo, James Sharman, Neal Valdez, Aniya Stanford
# -----------------------------------------------------
# Neal Valdez:
# - Ranking logic verification and edge-case checks
# -----------------------------------------------------

from typing import Any, Dict, List
import math

from .ranker_baseline import rank_resumes
from .validator_job_fit import validate_rankings_against_job
from .criteria import CANDIDATE_RANKING_CRITERIA, get_ranking_weights
from .ranker_fair import rank_candidates


def _is_number(x: Any) -> bool:
    try:
        float(x)
        return True
    except Exception:
        return False


def _in_0_1(x: Any, eps: float = 1e-9) -> bool:
    if not _is_number(x):
        return False
    v = float(x)
    return (-eps <= v <= 1.0 + eps)


def _pretty_fail(name: str, detail: str) -> Dict[str, Any]:
    return {"check": name, "pass": False, "detail": detail}


def _pretty_pass(name: str, detail: str = "") -> Dict[str, Any]:
    return {"check": name, "pass": True, "detail": detail}


def _make_edge_case_resumes() -> List[Dict[str, Any]]:
    return [
        {
            "full_name": "Case Normal",
            "skills": ["Python", "SQL", "Linux", "Azure"],
            "work_experience": "IT Support Intern (2024 - Present) Supported users, tickets, Windows, networking.",
            "education": "B.S. Information Technology, KSU (2026)",
            "projects": "Spotify API automation using Node.js and Azure Functions.",
            "relevant_coursework": "Cloud Computing, Cybersecurity, Networking",
            "raw_text": "Python SQL Linux Azure internship 2024 present",
            "extraction_mode": "text"
        },
        {
            "full_name": "Case No Work",
            "skills": "Python, SQL, Linux, AWS",
            "education": "B.S. Computer Science (2025)",
            "projects": ["Deployed Flask app", "Dockerized services"],
            "relevant_coursework": "",
            "raw_text": "python sql linux aws flask docker",
            "extraction_mode": "text"
        },
        {"full_name": "Case Only Skills", "skills": ["Java", "React", "Git"], "raw_text": "", "extraction_mode": "text"},
        {"full_name": "Case Empty"},
        {
            "full_name": "Case Weird Types",
            "skills": None,
            "work_experience": ["Cashier", 2023, None, "Assisted customers 05/2023 - 08/2023"],
            "education": 12345,
            "projects": {"name": "Project X"},
            "relevant_coursework": ["", "Cloud", None, "Linux"],
            "raw_text": None,
            "extraction_mode": "ocr"
        },
        {
            "full_name": "Case Normal",
            "skills": "Kubernetes, Docker, Azure",
            "work_experience": "DevOps Intern 2025 - Present",
            "education": "B.S. IT (2026)",
            "projects": "CI/CD pipelines",
            "relevant_coursework": "",
            "raw_text": "docker kubernetes azure devops intern",
            "extraction_mode": "text"
        },
    ]


def check_baseline_ranker(resume_list: List[Dict[str, Any]], job_description: str) -> List[Dict[str, Any]]:
    checks = []
    try:
        out = rank_resumes(resume_list, job_description)
    except Exception as e:
        return [_pretty_fail("baseline_runs", f"rank_resumes crashed: {e!r}")]

    checks.append(_pretty_pass("baseline_runs"))

    if not isinstance(out, list):
        return [_pretty_fail("baseline_returns_list", f"Expected list, got {type(out)}")]

    for i, row in enumerate(out):
        if not isinstance(row, dict):
            return [_pretty_fail("baseline_row_is_dict", f"Row {i} type={type(row)}")]
        if "candidate_name" not in row or "score" not in row:
            return [_pretty_fail("baseline_row_keys", f"Row {i} keys={list(row.keys())}")]
        if not _is_number(row["score"]) or not _in_0_1(row["score"]):
            return [_pretty_fail("baseline_score_bounds", f"Row {i} score={row['score']!r}")]

    scores = [float(r["score"]) for r in out]
    if scores != sorted(scores, reverse=True):
        checks.append(_pretty_fail("baseline_sorted_desc", f"Scores not sorted: {scores[:10]}"))
    else:
        checks.append(_pretty_pass("baseline_sorted_desc"))

    out2 = rank_resumes(resume_list, job_description)
    if out != out2:
        checks.append(_pretty_fail("baseline_deterministic", "Outputs differ across repeated calls"))
    else:
        checks.append(_pretty_pass("baseline_deterministic"))

    return checks


def check_fair_ranker(resume_list: List[Dict[str, Any]], job_description: str) -> List[Dict[str, Any]]:
    checks = []
    try:
        out = rank_candidates(job_description=job_description, parsed_resumes=resume_list, top_n=10)
    except Exception as e:
        return [_pretty_fail("fair_runs", f"rank_candidates crashed: {e!r}")]

    checks.append(_pretty_pass("fair_runs"))

    if not isinstance(out, list):
        return [_pretty_fail("fair_returns_list", f"Expected list, got {type(out)}")]

    if len(out) == 0:
        return [_pretty_pass("fair_nonempty", "Returned empty list (ok if resume_list empty)")]

    required_keys = ["overall_score", "section_scores", "weights_used", "missing_sections", "full_name"]
    for i, row in enumerate(out):
        for k in required_keys:
            if k not in row:
                return [_pretty_fail("fair_row_keys", f"Row {i} missing {k}")]

        if not _is_number(row["overall_score"]) or not _in_0_1(row["overall_score"]):
            return [_pretty_fail("fair_overall_score_bounds", f"Row {i} overall_score={row['overall_score']!r}")]

        ss = row.get("section_scores", {})
        if not isinstance(ss, dict):
            return [_pretty_fail("fair_section_scores_dict", f"Row {i} section_scores type={type(ss)}")]

        for sec in get_ranking_weights(CANDIDATE_RANKING_CRITERIA).keys():
            if sec not in ss:
                return [_pretty_fail("fair_section_scores_complete", f"Row {i} missing {sec} score")]

        nw = row.get("weights_used", {})
        if not isinstance(nw, dict):
            return [_pretty_fail("fair_weights_used_dict", f"Row {i} weights_used type={type(nw)}")]

        if len(row.get("missing_sections", [])) < len(get_ranking_weights(CANDIDATE_RANKING_CRITERIA)):
            s = sum(float(v) for v in nw.values())
            if not math.isclose(s, 1.0, rel_tol=0.0, abs_tol=1e-3) and s != 0.0:
                return [_pretty_fail("fair_weights_sum", f"Row {i} weights sum={s} (expected ~1.0 or 0.0)")]

    scores = [float(r["overall_score"]) for r in out]
    if scores != sorted(scores, reverse=True):
        checks.append(_pretty_fail("fair_sorted_desc", f"Scores not sorted: {scores[:10]}"))
    else:
        checks.append(_pretty_pass("fair_sorted_desc"))

    out2 = rank_candidates(job_description=job_description, parsed_resumes=resume_list, top_n=10)
    if out != out2:
        checks.append(_pretty_fail("fair_deterministic", "Outputs differ across repeated calls"))
    else:
        checks.append(_pretty_pass("fair_deterministic"))

    return checks


def check_validation_pipeline(resume_list: List[Dict[str, Any]], job_description: str) -> List[Dict[str, Any]]:
    checks = []
    try:
        validations = validate_rankings_against_job(resume_list, job_description)
    except Exception as e:
        return [_pretty_fail("validator_runs", f"validate_rankings_against_job crashed: {e!r}")]

    checks.append(_pretty_pass("validator_runs"))

    if not isinstance(validations, list):
        return [_pretty_fail("validator_returns_list", f"Expected list, got {type(validations)}")]

    for i, row in enumerate(validations):
        for k in ["candidate_name", "score", "coverage_ratio", "present", "missing", "flags"]:
            if k not in row:
                return [_pretty_fail("validator_row_keys", f"Row {i} missing {k}")]
        if not _is_number(row["score"]) or not _in_0_1(row["score"]):
            return [_pretty_fail("validator_score_bounds", f"Row {i} score={row['score']!r}")]
        if not _is_number(row["coverage_ratio"]) or not _in_0_1(row["coverage_ratio"]):
            return [_pretty_fail("validator_coverage_bounds", f"Row {i} coverage_ratio={row['coverage_ratio']!r}")]

    checks.append(_pretty_pass("validator_outputs_valid"))
    return checks


def run_neal_verification_suite(resume_list: List[Dict[str, Any]], job_description: str) -> None:
    print("\n" + "#" * 90)
    print("Neal Valdez Verification Suite: Ranking Logic + Edge Cases")
    print("#" * 90)

    print("\n[1/3] Baseline ranker checks (Ada)")
    for c in check_baseline_ranker(resume_list, job_description):
        status = "PASS" if c["pass"] else "FAIL"
        print(f" - {status}: {c['check']} {('-> ' + c['detail']) if c['detail'] else ''}")

    print("\n[2/3] Fair ranker checks (Aniya)")
    for c in check_fair_ranker(resume_list, job_description):
        status = "PASS" if c["pass"] else "FAIL"
        print(f" - {status}: {c['check']} {('-> ' + c['detail']) if c['detail'] else ''}")

    print("\n[3/3] Validation pipeline checks (James)")
    for c in check_validation_pipeline(resume_list, job_description):
        status = "PASS" if c["pass"] else "FAIL"
        print(f" - {status}: {c['check']} {('-> ' + c['detail']) if c['detail'] else ''}")

    print("\n" + "#" * 90)
    print("Done. If any FAIL lines show up, that’s your debug starting point.")
    print("#" * 90 + "\n")
    