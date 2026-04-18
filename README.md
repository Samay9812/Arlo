# Resume Tailor

A personal job application tool that tailors your resume and generates interview prep — fast, honest, cost-efficient.

## Setup

### 1. Clone or download the project

### 2. Create a virtual environment
```bash
python -m venv venv
source venv/bin/activate  # Mac/Linux
venv\Scripts\activate     # Windows
```

### 3. Install dependencies
```bash
pip install -r requirements.txt
```

### 4. Add your API key
Copy `.env.example` to `.env` and add your Anthropic API key:
```bash
cp .env.example .env
```
Then open `.env` and replace `your_api_key_here` with your actual key from console.anthropic.com

### 5. Run the app
```bash
streamlit run app.py
```

---

## How it works

1. **Upload** — your resume PDF and paste the JD
2. **Match** — see how well your resume matches, confirm skills you have
3. **Resume** — get tailored bullet points, edit and download
4. **Interview Prep** — get structured answers for "about the company" and "why hire you"
5. **Apply** — click Applied to save everything to your Excel log

---

## Cost

Roughly $0.025 per application using Claude Haiku + Sonnet split.
At 50 applications/month that's ~$1.25/month.

---

## File structure

```
resume_tailor/
├── app.py              # Main Streamlit app
├── requirements.txt
├── .env                # Your API key (never commit this)
├── applications.xlsx   # Auto-created when you first apply
└── utils/
    ├── parser.py       # PDF parsing and text extraction
    ├── matcher.py      # Keyword extraction and match scoring
    ├── ai_calls.py     # All Claude API calls
    └── tracker.py      # Excel save logic
```
