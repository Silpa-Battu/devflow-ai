# DevFlow AI

LLM-assisted code review, CI/CD pipeline optimization and release risk analysis for mobile application development.

DevFlow AI recommends. The developer makes the final release decision.

## Status
- [x] Step 1: Backend skeleton + Ollama health check
- [x] Step 2: GitHub repository import, mobile project detection, changed-file analysis

## Run the backend (Windows)
```
cd C:\DevFlowAI-Clean\backend
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy ..\.env.example .env
uvicorn app.main:app --reload
```
Open http://127.0.0.1:8000/health

## Run tests
```
cd C:\DevFlowAI-Clean\backend
.venv\Scripts\activate
pytest
```

## API (Step 2)
| Method | Path | What it does |
|---|---|---|
| POST | `/repositories/import` | Download a public GitHub repo (recent history only) and detect platform, languages, build files, CI workflows |
| GET | `/repositories` | List imported repos |
| GET | `/repositories/{id}` | Repo details + detection |
| GET | `/repositories/{id}/commits` | Recent commits |
| GET | `/repositories/{id}/changes?base=HEAD~1&head=HEAD` | Changed files, line counts, categories, sensitive files |

Safety: only `https://github.com/owner/repo` URLs; size checked before download; shallow clone with a time limit; repository code is never executed; secret files (`.env`, keystores, `google-services.json`) are flagged and will never be sent to the AI model.
