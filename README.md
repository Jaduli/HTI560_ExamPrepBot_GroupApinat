# Exam Prep Bot prototype

React + Vite + Flask + Pipecat

## Requirements

- Python 3.10-3.12 for Pipecat
- Node.js 18+
- An API key and provider

## Run locally

Open Powershell and add a valid Git ssh key. Clone the repository: `git clone git@github.com:Jaduli/HTI560_ExamPrepBot_GroupApinat.git`

Navigate inside the project folder: `cd HTI560_ExamPrepBot_GroupApinat`

In the project root, create the Python environment and configure variables:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
Copy-Item .env.example .env
py -3.12 -m pip install -r backend\requirements.txt
```

Add your key to `.env`, then start Flask:

```powershell
py -3.12 backend\app.py
```

In a second terminal, start the React app:

```
npm install
npm run dev
```

Open link through terminal (normally `http://localhost:5173`).
Vite proxies `/api` requests to Flask at `http://127.0.0.1:5000`.

## Backend chat function

`POST /api/chat`
Accepts `multipart/form-data` with `message`, `message_history` (a JSON array), and optionally `pdf_file` (up to 10 MB) and `user_action`. PDF text is extracted and sent as context. Encrypted or scanned PDFs without extractable text are not supported. Images are currently not supported. `user_action=generate_multiple_choice` is used to generate a multiple-choice question based on the PDF. The question includes four options and one correct answer.

Expected response:
```json
{ "reply": "response/multiple choice json",
  "extracted_pdf_text": "pdf text" }
```

`extracted_pdf_text` can be used to keep PDF content in cache, removing the need to parse the PDF every time.

Multiple choice question JSON format:
```json
{
  "question": "Question text",
  "options": {
    "A": "First option",
    "B": "Second option",
    "C": "Third option",
    "D": "Fourth option"
  },
  "correct_answer": "A"
}
```

Optional backend health endpoint: `GET /api/health`.