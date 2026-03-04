# Smart Resume Screening - Team 01

This project implements a resume screening pipeline that parses candidate resumes, compares them against a job description, and ranks candidates based on their relevance to the position.

The system processes resumes in PDF format, extracts structured information, computes similarity between candidate qualifications and the job description, and produces a ranked list of candidates.

Project Components

parsing/
Handles resume processing and information extraction.
Includes PDF text extraction, OCR fallback, section detection, text cleaning, and validation.

matching/
Generates semantic representations of resumes and job descriptions and calculates similarity scores.

ranking/
Applies scoring criteria to evaluate candidate fit and produce a ranked candidate list.

data/
Contains input data used by the system.
- job_descriptions/ contains job description text files
- resumes/ contains candidate resumes in PDF format

scripts/
Contains executable scripts used to run demonstrations of the system pipeline.

Running the Demo

Install required dependencies:

pip install -r requirements.txt

Run the demo script:

python -m scripts.run_demo

The script will:
1. Load the job description
2. Parse candidate resumes
3. Generate embeddings
4. Compute similarity scores
5. Rank candidates based on job fit