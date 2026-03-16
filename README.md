# Smart Resume Screening - Team 01

This project implements a resume screening pipeline that parses candidate resumes, compares them against a job description, and ranks candidates based on their relevance to the position.

The system processes resumes in PDF format, extracts structured information, computes similarity between candidate qualifications and the job description, and produces a ranked list of candidates.

In addition to the core pipeline, the system now also includes a recruiter-facing dashboard interface and recruiter-ready interview question generation.

---

# Project Components

## parsing/
Handles resume processing and information extraction.  
Includes PDF text extraction, OCR fallback, section detection, text cleaning, and validation.

This component is responsible for:
- reading PDF resumes
- extracting text using PDF parsing tools
- using OCR when text cannot be extracted directly
- identifying sections such as education, work experience, skills, and projects
- cleaning extracted text for downstream processing

---

## matching/
Generates semantic representations of resumes and job descriptions and calculates similarity scores.

This component:
- converts resume content and job descriptions into embeddings
- performs similarity comparisons
- supports TF-IDF fallback if embedding models are unavailable
- supports generation of recruiter-ready interview questions based on candidate data

---

## ranking/
Applies scoring criteria to evaluate candidate fit and produce a ranked candidate list.

This component:
- scores resumes based on extracted sections
- produces explainable ranking output
- supports fairness-aware ranking logic that avoids over-penalizing candidates for missing resume sections
- outputs ranking explanations and section-level scores

---

## data/
Contains input data used by the system.

- `job_descriptions/` contains job description text files  
- `resumes/` contains candidate resumes in PDF format

These files are used when running the console demo pipeline.

---

## scripts/
Contains executable scripts used to run demonstrations of the system pipeline and recruiter interface.

Scripts include:

- `run_demo.py`  
  Runs the full resume screening pipeline from the command line.

- `run_dashboard.py`  
  Launches the recruiter dashboard using Streamlit.

- `recruiter_dashboard.py`  
  Contains the recruiter dashboard workflow and UI implementation.

---

# Running the Demo

Install required dependencies:

pip install -r requirements.txt

Installation of Tesseract (local system dependency for OCR):

Windows: winget install -e --id UB-Mannheim.TesseractOCR (native binary, not sure how to get this on Colab other than using packages.txt. it's the only way I can find to do OCR, which is needed for some resumes.)

MAC using Homebrew: brew install tesseract  
(If homebrew is not installed, run: /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"

Linux (or Colab) install TesseractOCR:

!apt-get update  
!apt-get install -y tesseract-ocr

Run the demo script:

python -m scripts.run_demo

The script will:

1. Load the job description  
2. Parse candidate resumes  
3. Generate embeddings  
4. Compute similarity scores  
5. Rank candidates based on job fit  

---

# Running the Recruiter Dashboard

The project also includes a recruiter dashboard that allows recruiters to review candidates visually.

Run the dashboard with:

streamlit run scripts/run_dashboard.py

The dashboard allows recruiters to:

- upload resume PDFs
- paste or edit the job description
- run resume screening directly from the interface
- view ranked candidates
- search candidates
- open candidate detail pages
- review score breakdowns
- generate recruiter-ready interview questions

---

# Additional Features

## Interview Question Generation
The system can generate recruiter-ready interview questions using:

- parsed resume content
- job description keywords
- candidate strengths identified during ranking

Question categories may include:

- technical questions
- skill questions
- general questions
- non-technical questions
- other questions

## Fair Ranking Logic
The ranking system includes fairness-aware scoring logic.

This approach evaluates candidates by available resume sections and avoids heavily penalizing candidates if a section is missing.

Ranking explanations may include:

- overall match score
- section-level scores
- missing resume sections
- ranking explanation summaries