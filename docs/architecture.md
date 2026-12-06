# DevFlow AI architecture

```mermaid
flowchart TB
    subgraph Entry points
        GA[GitHub Action<br/>PR comment + check]
        CLI[devflow CLI<br/>local repo, pre-push, any CI]
        UI[Next.js dashboard]
    end
    API[FastAPI backend]
    GA --> CLI
    UI --> API
    subgraph Engine [Analysis engine, shared by CLI and API]
        REPO[Repository intelligence<br/>import · detection · change analysis]
        RULES[Mobile rules<br/>Android + iOS]
        AI[AI review + assistant<br/>LLM provider interface]
        VAL[Validation & grounding]
        CI[CI/CD analysis<br/>logs · GitHub Actions · workflow checks]
        RISK[Risk & user impact]
        REL[Release policy]
    end
    CLI --> REPO
    API --> REPO
    REPO --> RULES & AI & CI
    AI --> VAL
    RULES & VAL & CI --> RISK --> REL
    REL --> OUT[Recommendation · report · human decision + audit trail]
    AI -. Ollama .-> LLM[(Local model<br/>Qwen3)]
    CI -. read-only API .-> GH[(GitHub)]
```

## Request flow (pull request in the dashboard)

1. `POST /pulls/import`: validate the link, check size and visibility with the GitHub API, shallow-clone
   the repository, fetch the PR head and merge base. Nothing in the repository is executed.
2. `POST /repositories/{id}/assessments`: change analysis, mobile rules, risk, and GitHub Actions evidence
   (failed steps, log analysis, history), then the release policy produces a recommendation.
3. Optional `POST …/reviews`: background AI review of the most important changed files. The model sees
   only changed lines (secrets redacted); findings are validated against the real diff.
4. `POST /assessments/{id}/decision`: the human approves or rejects; recorded once, never edited.

## Module map (`backend/app`)

| Package | Responsibility |
|---|---|
| `services/repositories` | Safe Git access, import, platform detection, change sets, PR mode |
| `services/rules` | Deterministic Android and iOS release checks |
| `services/review` | Diff context, secret redaction, AI review, output validation, background jobs |
| `services/assistant` | Explainable AI assistant: facts, code lookup, grounded explanations |
| `services/cicd` | CI log analysis, GitHub Actions evidence, workflow optimizations |
| `services/risk` | Transparent risk score and user-impact estimate |
| `services/release` | Release policy, assessment storage and audit trail, reports, PR comment |
| `llm` | Provider interface, Ollama provider, prompts and JSON schemas |
| `api` | HTTP routes; `cli.py` and `github_comment.py` are the non-HTTP entry points |
