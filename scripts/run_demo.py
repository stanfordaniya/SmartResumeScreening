# Local demo runner (VS Code)
# - Put PDFs in: data/resumes/
# - Put JD text in: data/job_descriptions/jd.txt

import os
from pathlib import Path

from parsing.pipeline import parse_resume_application
from matching.scoring import review_and_rank_resumes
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
    rank_candidates(
        job_description=job_description,
        parsed_resumes=parsed_resumes,
        top_n=10
    )


if __name__ == "__main__":
    main()