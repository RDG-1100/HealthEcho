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
- Deterministic emergency warning-sign screening.
- Multilingual emergency responses.
- Context-aware follow-up question planning.
- Clarification handling when information is unclear.
- Conversation-state tracking.
- FastAPI backend integrated with the frontend.
- Automated backend tests for extraction, safety, planning, and chat flow.

### Latest Backend Validation

| Test Category | Result |
|---|---:|
| Extraction tests | 16 passed |
| Safety tests | 22 passed |
| Conversation planner tests | 12 passed |
| Chat-flow tests | 5 passed |
| Full backend test suite | 90 passed |
| Python compilation | Passed |

The full test suite reported one existing Starlette deprecation warning.

**Testing limitation:** The manual browser and voice interaction check has not yet been completed. The automated test results do not establish clinical accuracy or guarantee real-world AI extraction accuracy.

---

## How HealthEcho Works

The current conversation pipeline follows this sequence:

1. The user speaks through the microphone.
2. Audio is recorded and automatically submitted after silence is detected.
3. Sarvam AI converts speech into text and identifies the language.
4. The backend receives the conversation history.
5. Emergency symptom extraction runs first.
6. Deterministic Python rules evaluate configured emergency warning signs.
7. If a warning sign is detected, the emergency response takes priority.
8. Otherwise, general health information is extracted from the conversation.
9. Extracted facts and their supporting evidence are validated.
10. The deterministic conversation planner decides the next action.
11. The backend returns a localized response and conversation state.
12. Sarvam AI generates speech for the assistant's response.

### Conversation Planner Actions

The planner currently supports three normal conversation actions:

| Action | Purpose |
|---|---|
| `ASK` | Ask a relevant follow-up question. |
| `CLARIFY` | Ask the user to clarify information that was not understood reliably. |
| `READY` | Indicate that the initial information-gathering stage has reached its completion condition. |

Emergency screening takes priority over these normal conversation actions.

`READY` does not mean the user is medically safe or that a diagnosis has been established. It only means the current information-gathering stage has reached its completion condition.

---

## Emergency Screening

The current prototype checks for four configured warning-sign concepts:

- Chest pain
- Breathing difficulty
- Possible stroke signs
- Loss of consciousness

Emergency screening is implemented using deterministic Python rules rather than relying only on an LLM prompt.

The current safety levels are:

| Level | Meaning |
|---|---|
| `RED` | A configured potential emergency warning sign was detected. |
| `UNSCREENED` | No configured warning sign was detected by the current rules. |

**Important:** `UNSCREENED` does not mean medically safe. The current warning-sign list is limited and is not a complete clinical triage system.

When a configured emergency warning sign is detected, the prototype provides an emergency-oriented response and directs the user to seek urgent help, including India's emergency number **112**.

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
│   │   ├── conversation_extractor.py
│   │   └── conversation_planner.py
│   │
│   ├── tests/
│   │   ├── test_extraction.py
│   │   ├── test_safety.py
│   │   ├── test_conversation_extractor.py
│   │   ├── test_conversation_planner.py
│   │   └── test_chat_flow.py
│   │
│   ├── requirements.txt
│   └── .env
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
- `action` — `EMERGENCY`, `ASK`, `CLARIFY`, or `READY`.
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

The latest reported full test result is **90 passing tests**. Run the tests again after making changes.

---

## Current Limitations

- HealthEcho does not diagnose diseases.
- It does not prescribe medication or dosages.
- Emergency screening currently covers only four configured warning-sign concepts.
- `UNSCREENED` must not be interpreted as proof of safety.
- LLM-based extraction can make mistakes and requires further real-world evaluation.
- Evidence matching confirms that extracted evidence appears in a user message; it does not prove that the interpretation is clinically correct.
- The conversation planner is an initial information-gathering workflow, not a clinically validated questionnaire.
- The trusted medical knowledge base and RAG pipeline have not yet been implemented.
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