# Smart Resume Screening - Team 01

Smart Resume Screening is a recruiter support prototype that compares resumes against a job description, ranks candidates by relevance, and provides explanation details and interview questions to support recruiter review.

The system supports both `.pdf` and `.docx` resumes and includes:

- resume parsing with structured field extraction
- text-first PDF extraction with OCR fallback
- semantic matching against a job description
- candidate ranking with section-based scoring
- fairness-aware ranking logic
- a Streamlit recruiter dashboard
- local SQLite storage for parsed resumes and ranking results

This project is designed as a decision-support tool. It does **not** make final hiring decisions and does **not** automatically reject candidates.

---

## Project Features

### Resume Parsing
The parsing pipeline extracts and organizes resume content into structured fields such as:

- full name
- email
- phone number
- education
- work experience
- skills
- projects
- relevant coursework

The parser supports both PDF and DOCX resume files.

### Text Extraction
For PDF resumes, the system uses a text-first approach and falls back to OCR when direct text extraction is not sufficient. OCR requires a local Tesseract installation.

### Semantic Matching
The matching layer compares resume content to the job description using semantic similarity. The project also includes a TF-IDF fallback path if embedding-based matching is unavailable.

### Candidate Ranking
Candidates are ranked using section-based scoring across resume content such as work experience, skills, projects, education, and relevant coursework. The ranking logic includes fairness-aware handling for missing sections so candidates are not overly penalized when a section is absent.

### Recruiter Dashboard
The Streamlit dashboard allows a recruiter to:

- upload multiple PDF or DOCX resumes
- paste or edit a job description
- run screening from the interface
- view ranked candidates
- search candidates by name, email, or resume file
- open a candidate detail view
- review overall scores and section-level details
- generate interview questions on demand for an individual candidate

### Local Storage
The project stores parsed resume data and ranking results in a local SQLite database:

- `data/recruiter_dashboard.db`

The console demo also stores generated interview questions in SQLite.

---

## Project Structure

```text
SmartResumeScreening/
├── data/
│   ├── job_descriptions/
│   │   └── jd.txt
│   ├── resumes/
│   └── recruiter_dashboard.db
├── matching/
│   ├── embeddings.py
│   ├── interview_questions.py
│   ├── scoring.py
│   └── tfidf.py
├── parsing/
│   ├── cleaning.py
│   ├── exceptions.py
│   ├── extractor.py
│   ├── ocr.py
│   ├── pipeline.py
│   ├── sections.py
│   └── validators.py
├── ranking/
│   ├── criteria.py
│   ├── ranker_baseline.py
│   ├── ranker_fair.py
│   ├── validator_job_fit.py
│   └── verification_suite.py
├── scripts/
│   ├── recruiter_dashboard.py
│   ├── run_dashboard.py
│   └── run_demo.py
├── storage/
│   └── persistence.py
├── requirements.txt
└── README.md
```

### Folder Overview

- `parsing/`  
  Resume extraction, OCR fallback, cleaning, section parsing, validation, and parsing-related exceptions.

- `matching/`  
  Embedding-based matching, TF-IDF fallback, similarity scoring, and interview question generation.

- `ranking/`  
  Candidate scoring criteria, baseline ranking, fairness-aware ranking, and ranking validation helpers.

- `storage/`  
  SQLite connection, schema, and persistence logic for parsed resumes, rankings, and interview questions.

- `scripts/`  
  Runnable entry points for the console demo and the Streamlit dashboard, including `run_demo.py` and `run_dashboard.py`.  
  `recruiter_dashboard.py` contains dashboard UI logic used by `run_dashboard.py` - not meant to be run independently.

- `data/`  
  Sample job descriptions, resumes, and the local SQLite database.

---

## Requirements

Install Python dependencies with:

```bash
pip install -r requirements.txt
```

The project dependencies include:

- PyMuPDF
- pdfplumber
- pytesseract
- Pillow
- sentence-transformers
- scikit-learn
- numpy
- torch
- pandas
- streamlit
- python-docx

---

## Tesseract OCR Installation

Tesseract is required for OCR fallback on scanned or image-based PDF resumes.

### Windows
```bash
winget install -e --id UB-Mannheim.TesseractOCR
```

### macOS
```bash
brew install tesseract
```

If Homebrew is not installed:

```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```

### Ubuntu / Linux
```bash
sudo apt update
sudo apt install -y tesseract-ocr
```

---

## Running the Console Demo

The console demo reads resumes from `data/resumes/` and the job description from `data/job_descriptions/jd.txt`.

Run:

```bash
python -m scripts.run_demo
```

The demo workflow:

1. Loads the job description
2. Parses supported resume files from `data/resumes/`
3. Extracts structured resume content
4. Computes matching and ranking results
5. Generates interview questions for top candidates
6. Stores results in the local SQLite database

Supported resume file types in the demo:

- `.pdf`
- `.docx`

---

## Running the Recruiter Dashboard

Launch the Streamlit dashboard with:

```bash
streamlit run scripts/run_dashboard.py
```

In the dashboard, a recruiter can:

- upload multiple PDF or DOCX resumes
- paste the target job description
- run screening
- review ranked candidates
- search candidates
- open candidate detail pages
- review score details and ranking explanations
- generate interview questions on demand for a selected candidate

---

## Data Storage

The project uses SQLite for local persistence.

Default database path:

```text
data/recruiter_dashboard.db
```

Stored data includes:

- parsed resume text and structured resume fields
- ranked candidate results
- generated interview questions when using the console demo workflow

---

## Design Notes

This project is intended to support early-stage recruiter review.

Key design choices include:

- no automatic candidate rejection
- transparency through score details and explanations
- local processing and local storage
- support for multiple resume formats
- OCR fallback for scanned PDFs
- fairness-aware handling of missing resume sections

---

## Limitations

This is a prototype and has some practical limitations:

- OCR quality depends on the quality of the source document
- resume formatting can affect extraction accuracy
- generated interview questions should be reviewed by a human recruiter
- results are intended to support recruiter judgment, not replace it

---

## Sample Input Locations

- Job description: `data/job_descriptions/jd.txt`
- Sample resumes: `data/resumes/`

---

## Team

Team 01  - 
Smart Resume Screening Capstone Project for IT 4983
James Sharman, Aniya Stanford, Terrence Wesh, Neal Valdez, and Ada Guo