# Study Partner - AI Practice Assistant

A dynamic, web-based study tool that generates practice quizzes directly from your PDF or PowerPoint (.pptx) study material using an AI language model. Built with a lightweight **Flask** backend, **HTMX** for smooth interactive UI, and **Tailwind CSS** for modern styling.

## Prerequisites

To run this app locally, you will need:

- **Python 3.10-3.14** (for the Flask backend)
- **Node.js and npm** (for compiling Tailwind CSS)
- **An API Key** from Groq, DeepSeek, or OpenAI (to power the AI)

## Environment Setup

### Install Python Dependencies

Open your terminal in the project folder and install the required Python packages (replace -3.12 with your Python version):

```bash
py -3.12 -m pip install -r requirements.txt
```

### Configure Your API Key

Create a `.env` file in the root directory and add your AI provider settings. You can use the `.env.example` file as a guide. For example, if you are using Groq:

```ini
SECRET_KEY=your_secret_flask_key_here
API_PROVIDER=groq
API_KEY=gsk_your_groq_api_key_here
AI_MODEL=openai/gpt-oss-120b
```

_(If you are using OpenAI, set `API_PROVIDER=openai` and use your OpenAI key)._

## Running the App

### Start the application

In a terminal window, start the Python server:

```bash
py -3.12 run.py
```

Once it's running, open your web browser and go to:
**http://localhost:5000**

## Developing the Application

When developing the application front-end, you will need to install Tailwind and keep it running in a separate terminal window.

### Install Node Dependencies

Install the tools needed to build the Tailwind CSS styles:

```bash
npm install
```

### Terminal 1: Start the Tailwind CSS Watcher

This command watches your HTML files and automatically rebuilds the CSS whenever you make styling changes:

```bash
npm run tailwind-watch
```

_(Leave this running in the background)._

### Terminal 2: Start the Flask Backend

In a new terminal window, start the Python server:

```bash
python run.py
```

## Project Structure

- `app/routes/` - HTTP endpoints (`GET /`, `POST /api/chat`, and `POST /api/generate_questions`)
- `app/services/` - AI client and PDF/PowerPoint text extraction logic
- `app/templates/` - Jinja HTML templates (and HTMX partials)
- `app/static/js/` - Client-side interactivity (file upload & chat state)
