# HealthEcho

**A Voice-First, Multilingual Healthcare Information Assistant**

HealthEcho is a voice-first healthcare information assistant designed to help users explain their health concerns naturally, understand what information is missing, and move through a guided conversation before receiving trustworthy health information.

The goal is to make healthcare information more accessible through natural, multilingual conversations rather than overwhelming users with generic chatbot responses.

> **Important:** HealthEcho is an experimental software prototype, not a medical device or a substitute for professional medical care. It does not diagnose diseases or prescribe medication. Its current emergency screening covers only a limited set of warning signs and is not a comprehensive medical triage system.

---

## Current Development Status

The current development milestone focuses on voice interaction, multilingual speech processing, health-information extraction, emergency screening, and deterministic conversation planning.

### Implemented Features

- Voice recording using the browser's MediaRecorder API.
- Automatic recording stop using silence detection.
- Speech-to-text integration using Sarvam AI.
- Automatic language detection for supported speech input.
- English, Hindi, and Bengali conversation support.
- Text-to-speech integration using Sarvam AI.
- Structured extraction of reported symptoms and health-related information.
- Evidence validation against original user messages.
- Contextual intent classification for health concerns, health questions,
  clarification answers and general conversation.
- Deterministic emergency warning-sign screening.
- Multilingual emergency responses.
- Context-aware follow-up question planning.
- Per-conversation fact IDs, correction history, question records and unresolved slots.
- Pending-question-aware clarification retries and advice-intent handling.
- Experimental urgency assessment returned as metadata only.
- Clarification handling when information is unclear.
- Conversation-state tracking.
- FastAPI backend integrated with the frontend.
- Automated backend tests for extraction, safety, planning, and chat flow.

### Latest Backend Validation

| Test Category | Result |
|---|---:|
| Full backend test suite | 202 passed |
| Python compilation | Passed |
| Frontend production build | Passed |

The backend tests reported one existing Starlette deprecation warning. The
frontend build reported existing Vite, Tailwind, and font-asset warnings.

**Testing limitation:** The manual browser and voice interaction check has not yet been completed. The automated test results do not establish clinical accuracy or guarantee real-world AI extraction accuracy.

---

## How HealthEcho Works

The current conversation pipeline follows this sequence:

1. The user speaks through the microphone.
2. Audio is recorded and automatically submitted after silence is detected.
3. Sarvam AI converts speech into text and identifies the language.
4. The backend receives the conversation history and loads its validated
   conversation state.
5. A deterministic multilingual regex screen checks each user message before
   any provider request.
6. If no raw warning is detected, emergency and contextual health extraction
   run concurrently through the shared Sarvam client.
7. Deterministic Python rules evaluate configured emergency warning signs.
8. If a warning sign is detected, the emergency response takes priority.
9. Otherwise, facts, evidence, intent, corrections and question answers are
   validated against the conversation and stored state.
10. The planner uses Sarvam suggestions with deterministic validation and a
    small symptom-specific fallback, rather than a universal fixed sequence.
11. A prototype urgency assessment is returned as clearly marked metadata;
    it does not change chat routing.
12. The backend returns a localized response and conversation state.
13. Sarvam AI generates speech for the assistant's response.

### Conversation Planner Actions

The planner currently supports five conversation actions:

| Action | Purpose |
|---|---|
| `ASK` | Ask a relevant follow-up question. |
| `CLARIFY` | Ask the user to clarify information that was not understood reliably. |
| `READY` | Indicate that the initial information-gathering stage has reached its completion condition. |
| `GENERAL_REPLY` | Respond to non-health conversation or safely limit a general health question. |

Emergency screening takes priority over these normal conversation actions.

`READY` does not mean the user is medically safe or that a diagnosis has been established. It only means the current information-gathering stage has reached its completion condition.

When an answer is unclear, the planner re-asks the pending question with
context once, then continues with the remaining flow. Advice intent is
recorded by extraction; the planner completes core intake and asks the
warning-sign question before proceeding to `READY`.

---

## Emergency Screening

The current prototype checks for five configured warning-sign concepts:

- Chest pain
- Breathing difficulty
- Possible stroke signs
- Loss of consciousness
- Sudden severe headache warning signs

Emergency screening is implemented using deterministic Python rules rather than relying only on an LLM prompt.

The current safety levels are:

| Level | Meaning |
|---|---|
| `RED` | A configured potential emergency warning sign was detected. |
| `UNSCREENED` | No configured warning sign was detected by the current rules. |

**Important:** `UNSCREENED` does not mean medically safe. The current warning-sign list is limited and is not a complete clinical triage system.

When a configured emergency warning sign is detected, the prototype provides an emergency-oriented response and directs the user to seek urgent help, including India's emergency number **112**.

### Experimental urgency assessment

The backend also returns an `urgency_assessment` based on extracted active
facts. Its tiers and rules are an unvalidated prototype, require qualified
clinical review, and are metadata only: they do not trigger or override the
existing emergency response or conversation flow. Do not interpret these
tiers as medical advice or a validated triage result.

---

## Technology Stack

### Frontend
- React
- Vite
- JavaScript
- MediaRecorder API
- Web Audio API

### Backend
- Python
- FastAPI
- Pydantic
- HTTPX
- pytest

### AI and Speech Services
- Sarvam AI Speech-to-Text
- Sarvam AI language model API
- Sarvam AI Text-to-Speech

---

## Project Structure

```text
HealthEcho/
│
├── Frontend/
│   ├── src/
│   │   ├── components/
│   │   │   └── VoiceOrb.jsx
│   │   └── pages/
│   │       └── Home.jsx
│   ├── package.json
│   └── ...
│
├── Backend/
│   ├── main.py
│   │
│   ├── health_safety/
│   │   ├── schemas.py
│   │   ├── extractor.py
│   │   ├── rules.py
│   │   ├── conversation_schemas.py
│   │   ├── conversation_memory.py
│   │   ├── conversation_extractor.py
│   │   ├── conversation_planner.py
│   │   ├── llm.py
│   │   ├── messages.py
│   │   ├── outcome.py
│   │   └── urgency.py
│   │
│   ├── tests/
│   │   ├── test_extraction.py
│   │   ├── test_safety.py
│   │   ├── test_conversation_extractor.py
│   │   ├── test_conversation_planner.py
│   │   ├── test_conversation_memory.py
│   │   ├── test_conversation_schemas.py
│   │   ├── test_screen_emergency.py
│   │   ├── test_outcome.py
│   │   ├── test_urgency.py
│   │   └── test_chat_flow.py
│   │
│   ├── requirements.txt
│   └── .env.example
│
└── README.md
```

*This is an overview of the relevant files; your repository may contain additional files.*

---

## Getting Started

### Prerequisites

- Python installed
- Node.js and npm installed
- Sarvam AI API key

### 1. Clone the Repository

```powershell
git clone <YOUR_GITHUB_REPOSITORY_URL>
cd HealthEcho
```

Replace the placeholder with your actual GitHub repository URL.

### 2. Backend Setup

Open a terminal in VS Code:

```powershell
cd Backend
```

Create a virtual environment:

```powershell
python -m venv venv
```

Activate it:

```powershell
.\venv\Scripts\Activate.ps1
```

Install dependencies:

```powershell
pip install -r requirements.txt
```

Create a `.env` file inside the Backend folder:

```env
SARVAM_API_KEY=your_sarvam_api_key
```

Never upload this file or expose your API key in frontend code.

### 3. Start the Backend

From the Backend folder:

```powershell
python -m uvicorn main:app --reload --port 8000
```

Backend URL:

```text
http://127.0.0.1:8000
```

Interactive API documentation:

```text
http://127.0.0.1:8000/docs
```

### 4. Frontend Setup

Open another terminal:

```powershell
cd Frontend
```

Install dependencies:

```powershell
npm install
```

Start the frontend:

```powershell
npm run dev
```

Vite will display the local development URL, usually:

```text
http://localhost:5173
```

---

## Backend API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/` | Backend health check |
| POST | `/api/stt` | Convert uploaded speech into text and detect language |
| POST | `/api/chat` | Perform emergency screening, extract health context, and plan the next conversation action |
| POST | `/api/tts` | Convert assistant text into speech |

### Chat Response

The `/api/chat` endpoint returns:

- `reply` — localized assistant response.
- `action` — `EMERGENCY`, `ASK`, `CLARIFY`, `READY`, or `GENERAL_REPLY`.
- `safety` — emergency-screening result.
- `conversation_state` — current conversation stage and tracked information categories.

Supported language codes:

- `en-IN` — English
- `hi-IN` — Hindi
- `bn-IN` — Bengali

For the exact request and response schemas, refer to the FastAPI documentation at `/docs`.

---

## Running Backend Tests

Run these commands from the Backend directory.

### Run the Complete Test Suite

```powershell
.\venv\Scripts\python.exe -m pytest -v
```

### Run Individual Test Groups

```powershell
.\venv\Scripts\python.exe -m pytest .\tests\test_extraction.py -v

.\venv\Scripts\python.exe -m pytest .\tests\test_safety.py -v

.\venv\Scripts\python.exe -m pytest .\tests\test_conversation_extractor.py -v

.\venv\Scripts\python.exe -m pytest .\tests\test_conversation_planner.py -v

.\venv\Scripts\python.exe -m pytest .\tests\test_chat_flow.py -v
```

### Check Python Compilation

```powershell
.\venv\Scripts\python.exe -m compileall .\health_safety .\main.py .\tests
```

The latest backend test run completed with **202 passed**.

---

## Current Limitations

- HealthEcho does not diagnose diseases.
- It does not prescribe medication or dosages.
- Emergency screening currently covers five configured warning-sign concepts,
  including sudden severe headache; it is not comprehensive.
- `UNSCREENED` must not be interpreted as proof of safety.
- LLM-based extraction can make mistakes and requires further real-world evaluation.
- Evidence matching confirms that extracted evidence appears in a user message; it does not prove that the interpretation is clinically correct.
- The conversation planner is an initial information-gathering workflow, not a clinically validated questionnaire.
- The trusted medical knowledge base and RAG pipeline have not yet been implemented.
- Final responses use conservative local templates; they do not have trusted medical-source grounding. They explicitly disclose this limitation and recommend professional assessment when appropriate.
- Manual end-to-end browser and voice testing remains outstanding.

---

## Upcoming Development: Retrieval-Augmented Generation (RAG)

The next major milestone is to connect HealthEcho with reliable and traceable medical information.

Planned implementation:

1. Identify trustworthy medical and public-health sources.
2. Collect and process relevant health documents.
3. Preserve source names, URLs, and publication or review dates.
4. Split documents into meaningful chunks.
5. Generate embeddings for the documents.
6. Store embeddings in a vector database.
7. Retrieve relevant information based on the user's reported situation.
8. Generate concise responses grounded in retrieved sources.
9. Display source references and communicate uncertainty.
10. Evaluate retrieval quality and unsupported-answer behaviour.

No custom LLM training or fine-tuning has been performed. The current prototype uses the Sarvam AI API.

---

## Project Goal

HealthEcho aims to make healthcare information more accessible through natural, multilingual, voice-first conversations.

**Listen carefully. Ask relevant questions. Prioritize safety. Provide trustworthy, understandable health information.**
PACKAGES TO INSTALL.
# HealthEcho

**A multilingual, voice-first AI health assistance platform.**

HealthEcho helps users communicate their health concerns naturally and receive preliminary health information through conversational AI. It is designed to support English, Hindi, and Bengali.

The platform combines:
- **React + Vite** — Frontend
- **Python + FastAPI** — Backend API
- **Sarvam AI** — Multilingual conversational intelligence
- **Deterministic Python safety engine** — Independent emergency screening
- **Speech-to-Text and Text-to-Speech** — Voice interaction

> HealthEcho is a health information prototype, not a replacement for professional medical diagnosis or treatment.

---

## 1. Prerequisites

Install the following software before running the project.

| Software | Purpose |
|---|---|
| Node.js (LTS) | Frontend runtime |
| npm | Frontend package manager |
| Python 3.11+ | Backend runtime |
| pip | Python package manager |
| Git | Repository management |
| VS Code (recommended) | Development environment |

### Download links

- Node.js: https://nodejs.org/
- Python: https://www.python.org/downloads/
- Git: https://git-scm.com/downloads
- VS Code: https://code.visualstudio.com/

Verify the installations:

```powershell
node --version
npm --version
python --version
pip --version
git --version
```

---

## 2. Clone the Repository

```powershell
git clone YOUR_REPOSITORY_URL
cd HealthEcho
```

Replace `YOUR_REPOSITORY_URL` with the actual GitHub repository URL.

The project contains two main directories:

```text
HealthEcho/
│
├── Frontend/
│
├── Backend/
│
└── README.md
```

---

## 3. Frontend Setup

The frontend uses React and Vite.

### Step 1: Navigate to Frontend

```powershell
cd Frontend
```

### Step 2: Install dependencies

```powershell
npm install
```

This installs the dependencies declared in `package.json`.

You do not need to install React, Vite, or individual frontend libraries globally.

### Step 3: Start the development server

```powershell
npm run dev
```

Vite will display a local development URL, usually:

```text
http://localhost:5173
```

Open the displayed URL in your browser.

---

## 4. Backend Setup

The backend uses Python and FastAPI.

### Step 1: Open a second terminal

Navigate to the backend directory:

```powershell
cd Backend
```

### Step 2: Create a virtual environment

```powershell
python -m venv venv
```

### Step 3: Activate the virtual environment

For Windows PowerShell:

```powershell
.\venv\Scripts\Activate.ps1
```

If PowerShell blocks activation, run:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

Then activate the environment again.

### Step 4: Upgrade pip

```powershell
python -m pip install --upgrade pip
```

### Step 5: Install backend dependencies

```powershell
pip install -r requirements.txt
```

The backend dependency list includes:

| Package | Purpose |
|---|---|
| FastAPI | REST API framework |
| Uvicorn | ASGI application server |
| Pydantic | Data validation and schemas |
| Sarvam AI SDK | AI provider integration |
| HTTPX | HTTP client |
| python-dotenv | Environment configuration |
| python-multipart | Multipart and form-data support |
| pytest | Backend testing |

### Step 6: Configure environment variables

Create a local `.env` file inside `Backend/` if the project does not already provide one.

Configure the environment variables required by the backend.

At minimum, the Sarvam API credential must be configured if the application uses live Sarvam requests:

```env
SARVAM_API_KEY=your_sarvam_api_key
```

Use the actual variable names expected by the backend configuration. Check the existing configuration files before adding additional variables.

**Never commit `.env` or expose API credentials publicly.**

### Step 7: Start the backend

From the `Backend/` directory:

```powershell
uvicorn main:app --reload
```

The backend should be available at:

```text
http://127.0.0.1:8000
```

FastAPI interactive API documentation:

```text
http://127.0.0.1:8000/docs
```

---

## 5. Running the Complete Application

You need two terminals running simultaneously.

**Terminal 1 — Frontend**

```powershell
cd Frontend
npm install
npm run dev
```

**Terminal 2 — Backend**

```powershell
cd Backend
.\venv\Scripts\Activate.ps1
uvicorn main:app --reload
```

Open the frontend URL displayed by Vite.

Make sure the frontend API configuration points to the locally running backend.

---

## 6. Running Backend Tests

Activate the backend virtual environment and navigate to `Backend/`.

Run:

```powershell
pytest
```

To see detailed test output:

```powershell
pytest -v
```

---

## 7. Troubleshooting

| Problem | Possible solution |
|---|---|
| `npm` is not recognized | Install Node.js and restart the terminal |
| `python` is not recognized | Add Python to PATH |
| `ModuleNotFoundError` | Activate the virtual environment and install requirements |
| `Could not import module "main"` | Run Uvicorn from the `Backend/` directory |
| Sarvam authentication error | Check the API key and environment variable name |
| Frontend cannot connect to backend | Check the backend URL and CORS configuration |
| Port already in use | Stop the other process or use another port |
| PowerShell blocks venv activation | Use the process-scoped execution policy command above |

---

## 8. Technology Stack

| Layer | Technology |
|---|---|
| Frontend | React, Vite, JavaScript |
| Styling | Tailwind CSS |
| Backend | Python, FastAPI |
| Validation | Pydantic |
| Conversational AI | Sarvam AI |
| API server | Uvicorn |
| Voice interaction | Speech-to-Text and Text-to-Speech |
| Safety | Independent deterministic Python rules |
| Testing | Pytest |

---

## 9. Important Architecture Principle

HealthEcho follows a separation-of-responsibilities architecture:

**Sarvam AI — Conversational Intelligence**
- Understands the user's language and health concerns.
- Interprets symptoms and contextual information.
- Handles corrections and uncertainty.
- Selects relevant follow-up questions.
- Generates natural-language responses and general health guidance.

**Python — Orchestration and Safety**
- Manages conversation state and structured facts.
- Validates model output.
- Handles API requests and execution flow.
- Runs independent deterministic safety checks.
- Prevents unsafe AI-generated responses from overriding emergency decisions.

The AI assistant does not independently determine whether an emergency is safe to ignore.

---

## 10. Disclaimer

HealthEcho is an experimental health assistance platform.

It does not provide a confirmed medical diagnosis, replace a qualified healthcare professional, or guarantee that a user is safe.

For severe or emergency symptoms, seek immediate professional medical assistance.

---

**Developed as a multilingual, voice-first healthcare accessibility project.**