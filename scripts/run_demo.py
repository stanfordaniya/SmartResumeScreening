# Local demo runner (VS Code)
# - Put PDFs in: data/resumes/
# - Put JD text in: data/job_descriptions/jd.txt

import os
from pathlib import Path

from parsing.pipeline import parse_resume_application
from matching.scoring import review_and_rank_resumes
from matching.interview_questions import generate_questions_for_ranked_candidates
from ranking.ranker_fair import rank_candidates


def main():
    base = Path(__file__).resolve().parents[1]
    resumes_dir = base / "data" / "resumes"
    jd_path = base / "data" / "job_descriptions" / "jd.txt"

    if not jd_path.exists():
        raise FileNotFoundError(f"Missing job description file: {jd_path}")

    job_description = jd_path.read_text(encoding="utf-8").strip()
    if not job_description:
        raise ValueError("Job description is empty.")

    parsed_resumes = []

    for fn in sorted(os.listdir(resumes_dir)):
        if not fn.lower().endswith(".pdf"):
            continue

        pdf_path = str(resumes_dir / fn)
        parsed = parse_resume_application(pdf_path)

        if parsed:
            parsed_resumes.append(parsed)

    print(f"\nParsed resumes: {len(parsed_resumes)}")

    # Semantic matching review
    review_and_rank_resumes(parsed_resumes, job_description, top_n=10)

    # Fair ranking
    ranked_candidates = rank_candidates(
        job_description=job_description,
        parsed_resumes=parsed_resumes,
        top_n=10
    )

    # Recruiter-ready interview question generation for top candidates
    recruiter_question_sets = generate_questions_for_ranked_candidates(
        ranked_candidates=ranked_candidates,
        parsed_resumes=parsed_resumes,
        job_description=job_description,
        top_n=3
    )

    if recruiter_question_sets:
        print("\n" + "=" * 90)
        print("Recruiter-Ready Interview Questions")
        print("=" * 90)

        for packet in recruiter_question_sets:
            print(f"\nCandidate: {packet.get('candidate_name', 'Candidate')}")
            reviewed = packet.get("reviewed_questions", {})
            notes = packet.get("review_notes", [])

            for section_key in [
                "technical_questions",
                "skill_questions",
                "general_questions",
                "non_technical_questions",
                "other_questions",
            ]:
                items = reviewed.get(section_key, []) or []
                if items:
                    print(f"\n{section_key.replace('_', ' ').title()}:")
                    for q in items:
                        print(f" - {q}")

            if notes:
                print("\nReview Notes:")
                for n in notes:
                    print(f" - {n}")

        print("\n" + "=" * 90)


if __name__ == "__main__":
    main()