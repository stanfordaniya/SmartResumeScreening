# Local demo runner (VS Code)
# - Put PDFs in: data/resumes/
# - Put JD text in: data/job_descriptions/jd.txt

import os
from pathlib import Path

from parsing.pipeline import parse_resume_application
from matching.scoring import review_and_rank_resumes
from matching.interview_questions import generate_questions_for_ranked_candidates
from ranking.ranker_fair import rank_candidates

# -----------------------------------------------------
# Aniya Stanford
# Storage and persistence integration
# -----------------------------------------------------
from storage.persistence import (
    get_db_connection,
    close_db_connection,
    insert_parsed_resume,
    store_ranked_candidates,
    insert_interview_questions,
)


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
        if not fn.lower().endswith((".pdf", ".docx")):
            continue

        pdf_path = str(resumes_dir / fn)
        parsed = parse_resume_application(pdf_path)

        if parsed:
            # Aniya Stanford
            # Keep source filename attached for downstream storage / reference if needed.
            parsed["_source_file"] = fn
            parsed_resumes.append(parsed)

    print(f"\nParsed resumes: {len(parsed_resumes)}")

    # -----------------------------------------------------
    # Aniya Stanford
    # Open SQLite connection and store pipeline outputs
    # -----------------------------------------------------
    conn = get_db_connection()

    try:
        # -----------------------------------------------------
        # Store parsed resumes
        # -----------------------------------------------------
        resume_id_lookup = {}

        for parsed_resume in parsed_resumes:
            resume_id = insert_parsed_resume(conn, parsed_resume)

            email_key = (parsed_resume.get("email", "") or "").strip().lower()
            name_key = (parsed_resume.get("full_name", "") or "").strip().lower()

            if email_key:
                resume_id_lookup[email_key] = resume_id
            elif name_key:
                resume_id_lookup[name_key] = resume_id

        print(f"Stored parsed resumes in SQLite: {len(parsed_resumes)}")

        # Semantic matching review
        review_and_rank_resumes(parsed_resumes, job_description, top_n=10)

        # Fair ranking
        ranked_candidates = rank_candidates(
            job_description=job_description,
            parsed_resumes=parsed_resumes,
            top_n=10
        )

        # -----------------------------------------------------
        # Store ranked candidates
        # -----------------------------------------------------
        ranking_ids = store_ranked_candidates(
            conn=conn,
            ranked_candidates=ranked_candidates,
            job_description=job_description,
            resume_id_lookup=resume_id_lookup,
        )

        print(f"Stored ranking rows in SQLite: {len(ranking_ids)}")

        # Recruiter-ready interview question generation for top candidates
        recruiter_question_sets = generate_questions_for_ranked_candidates(
            ranked_candidates=ranked_candidates,
            parsed_resumes=parsed_resumes,
            job_description=job_description,
            top_n=3
        )

        # -----------------------------------------------------
        # Store interview question sets
        # -----------------------------------------------------
        stored_question_count = 0

        for packet in recruiter_question_sets:
            candidate_name = packet.get("candidate_name", "") or ""
            reviewed_questions = packet.get("reviewed_questions", {}) or {}

            email_value = ""
            for parsed_resume in parsed_resumes:
                parsed_name = (parsed_resume.get("full_name", "") or "").strip().lower()
                if parsed_name == candidate_name.strip().lower():
                    email_value = parsed_resume.get("email", "") or ""
                    break

            insert_interview_questions(
                conn=conn,
                candidate_name=candidate_name,
                email=email_value,
                job_description=job_description,
                questions=reviewed_questions,
            )
            stored_question_count += 1

        print(f"Stored interview question sets in SQLite: {stored_question_count}")

        # -----------------------------------------------------
        # Console output for recruiter-ready interview questions
        # -----------------------------------------------------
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

    finally:
        close_db_connection(conn)


if __name__ == "__main__":
    main()