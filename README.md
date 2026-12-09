# Minerva Parent Hub

Minerva Parent Hub is an independent prototype developed as part of the Minerva
Admissions AI Research project. It helps parents of prospective students,
especially international families, navigate admissions and financial aid
information.

## Live application

**[Live Demo](https://minerva-parent-hub.onrender.com/)**

The free Render service may take a minute to start after inactivity.

## Current features

### Public resources

- **Admissions guide** with application steps and links to official Minerva resources.
- **Financial Aid guide** covering the process, forms, parent responsibilities,
  and how to read an aid offer.
- **Financial Aid Resource Center** with searchable terminology, country-specific
  financial document references, and external resources. Quick View dialogs
  explain terms, documents, and tools without leaving the library.
- **Translation and currency guidance** with a fictional Kazakhstan payslip
  shown in Russian and English, currency references, and a practice converter.
- **Deadlines** by admission round, with official sources and links to plan ahead.

### Google-connected personal workspace (local prototype)

- Sign in with Google, then connect Drive separately to organize document
  bundles, past reporting choices, and financial aid outcomes by academic year.
- Public guides and the Resource Center remain accessible without sign-in.
- Configure Google OAuth and use fictional files for testing. See
  [Google Drive cabinet setup](docs/GOOGLE-DRIVE-CABINET.md).

## Run locally

Install Git and Python 3.10 or later, with Python available on your PATH. In
Windows Git Bash, run these commands from the directory where you want the clone.

```bash
git clone --branch feature/parent-invitations https://github.com/amireness/minerva-parent-hub.git
cd minerva-parent-hub
python -m venv .venv
source .venv/Scripts/activate
python -m pip install -r requirements.txt
export SECRET_KEY="$(python -c 'import secrets; print(secrets.token_hex(32))')"
python -m flask --app parenthub prepare-db
python -m flask --app parenthub run
```

Open [Parent Hub locally](http://127.0.0.1:5000/). The database preparation command
creates the SQLite tables and loads the public content.

## Tests

Run the suite from the repository root with the virtual environment active.

```bash
python -m pytest
```

## Tech stack

Python, Flask, SQLite, HTML, CSS, and JavaScript. The demo is hosted on Render.

## Disclaimer

Parent Hub is an independent research prototype, not an official Minerva
University admissions or financial aid system. It provides general information.
Minerva University makes official financial aid eligibility and document
acceptance decisions.
