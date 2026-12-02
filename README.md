# Minerva Parent Hub

Minerva Parent Hub is a parent-focused prototype that helps families understand
Minerva University's admissions and financial aid processes. It's an independent
project and is unaffiliated with Minerva's official portal.

## What it does

- The public **Admissions** guide covers application steps and deadlines.
- The public **Financial Aid** guide explains the aid process and how to prepare.
- Demo **parent accounts** offer a view of sample application progress and a
  **Planning** area for checklists, reminders, and questions.

## Live website

[Open Minerva Parent Hub](https://minerva-parent-hub.onrender.com/)

## Run locally

Install Python 3.10 or later, then clone the repository and create a virtual environment.

```sh
git clone https://github.com/amireness/minerva-parent-hub.git
cd minerva-parent-hub
python -m venv .venv
```

Activate the environment and set a Flask secret for this terminal session.

In Bash, use `source .venv/bin/activate` on macOS and Linux or
`source .venv/Scripts/activate` in Git Bash on Windows. Then run

```bash
export SECRET_KEY="$(python -c 'import secrets; print(secrets.token_hex(32))')"
```

In Windows PowerShell, run

```powershell
.\.venv\Scripts\Activate.ps1
$env:SECRET_KEY = python -c 'import secrets; print(secrets.token_hex(32))'
```

Install dependencies, initialize SQLite and load the public guide content, then start Flask.

```sh
python -m pip install -r requirements.txt
python -m flask --app parenthub prepare-db
python -m flask --app parenthub run
```

Open [http://127.0.0.1:5000/](http://127.0.0.1:5000/).

## Run tests

```sh
python -m pytest
```

## Tech stack

Flask, Python, SQLite, and HTML/CSS/JavaScript.
