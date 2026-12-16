# DevFlow AI

[![Backend tests](https://github.com/Silpa-Battu/devflow-ai/actions/workflows/tests.yml/badge.svg)](https://github.com/Silpa-Battu/devflow-ai/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/python-3.12%2B-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-backend-009688)
![Ollama](https://img.shields.io/badge/LLM-Ollama%20%2B%20Qwen3-black)
![License](https://img.shields.io/badge/license-MIT-green)

**LLM-assisted code review, CI/CD pipeline optimization and release risk analysis for mobile apps.**

**Watch:** [60-second explainer video](docs/devflow-ai-how-it-works.mp4) · **Live demo:** _coming soon_ · **Use on your repo:** [GitHub Action](docs/github-action.md) · **Deploy your own:** [guide](docs/deploy.md)

DevFlow AI looks at what changed in a mobile app repository, reviews the changes with a local LLM,
explains every finding with real code evidence, and recommends whether a release is ready.
**It recommends. The developer decides.** It never approves or ships a release by itself.

---

## Use it

**1. On every pull request (GitHub Action).** Add `.github/workflows/devflow.yml` to your repository:

```yaml
name: DevFlow AI
on: pull_request
permissions:
  contents: read
  pull-requests: write
jobs:
  release-check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - uses: Silpa-Battu/devflow-ai@v1
```

Every PR then gets a DevFlow AI comment (updated on each push) with the release recommendation,
mobile rule findings with code evidence, the risk score with every factor explained, and a rollout
plan. The check fails when the change is blocked, e.g. a hardcoded API key. DevFlow AI runs this
same action on its own pull requests. [More details](docs/github-action.md).

Tune it per repository with a `.devflow.yml` file: turn rules off, change severities, ignore paths,
mark critical code, set when the check fails. See [configuration and rule reference](docs/configuration.md).

**2. Any CI system, or before you push (command line).** Install with
`pip install "git+https://github.com/Silpa-Battu/devflow-ai@v1#subdirectory=backend"`, then run `devflow check`.
Ready-to-copy setups for GitLab CI, Bitrise, Jenkins and a pre-push hook: [CI integrations](docs/ci-integrations.md).
On Windows from a clone you can also use `devflow.bat`:

```
C:\DevFlowAI-Clean\devflow.bat check                 # compare with origin/main
C:\DevFlowAI-Clean\devflow.bat check --ai            # + local AI review (Ollama)
C:\DevFlowAI-Clean\devflow.bat check --ci-log build.log --format markdown --output report.md
```

Exit code 1 when the result is blocked (`--fail-on blocked|warnings|never`), so it works in any CI
system or as a Git pre-push hook.

**3. When you're stuck (Explainable AI assistant).** Paste an error, stack trace or CI log, or ask a
question, in the dashboard or on the command line:

```
gradlew assembleDebug 2>&1 | C:\DevFlowAI-Clean\devflow.bat explain
C:\DevFlowAI-Clean\devflow.bat explain --log build.log "why does this only fail in CI?"
```

DevFlow first shows **verified facts**: the exact failing log lines, and the real code at the file and line
the error points to (found in your repository, secrets redacted). Then the local AI explains what happened,
the likely causes, and step-by-step fixes, how to verify the fix and how to prevent it. Every cause must cite
a fact; causes that don't are labelled *not backed by a fact*. If the AI is slow or offline, DevFlow's instant
explanation is shown instead. Findings and CI failures in the dashboard have an **Explain** button.

**4. Dashboard and API.** Paste a PR link, run the AI review, see CI failures with log evidence, and
record the human approve/reject decision with an audit trail (see *Run it locally* below).

## Live demo

[`demo/`](demo/) contains **ShopLite**, a small Android app with a pull request full of realistic release
mistakes (a hardcoded payment secret, a debuggable release build, cleartext traffic and more). One script turns it
into a real repository; push it to GitHub and DevFlow AI blocks the PR with line-by-line findings.
See [demo/README.md](demo/README.md).

## How DevFlow AI fits with the tools you already use

| Tool | What it does | What DevFlow adds |
|---|---|---|
| Android Lint | Checks the whole Android codebase | Looks only at **what this PR changes** and what that means for the **release**; covers **iOS** too |
| GitHub secret scanning | Detects known secret formats | Also flags mobile secret files (keystores, `google-services.json`, `.env`) and blocks the PR |
| Dependabot | Opens dependency update PRs | Flags risky dependency changes in any PR: downgrades, major jumps, pre-releases |
| Danger | A framework for writing your own PR rules | Mobile release rules, risk scoring and CI failure analysis out of the box |

**Privacy:** the action and CLI run entirely on your CI machine. No code is sent to any service; the AI review
is local (Ollama) and optional.

## Why

Before every mobile release, developers piece together answers by hand: *What changed? Did it
break anything? Why did the pipeline fail? Is it safe to ship?* Code review tools, CI dashboards
and crash tools each answer part of this, separately. DevFlow AI connects code changes, pipeline
evidence and release risk into **one explained, auditable decision**, built for Android and iOS
release workflows.

## How it works

```mermaid
flowchart LR
    A[GitHub repo / PR] --> B[Repository intelligence<br/>platform, languages, build files]
    B --> C[Change analysis<br/>files, lines, categories]
    C --> D[AI code review<br/>Ollama + Qwen3, local]
    C --> E[Mobile rules<br/>manifest, Gradle, versions]
    D --> F[Validation<br/>real files, lines, evidence]
    E --> G[Risk + impact estimate]
    F --> G
    H[CI/CD logs] --> G
    G --> I[Release recommendation]
    I --> J{Developer approval}
```

## Design principles

| Principle | What it means in the code |
|---|---|
| **Never trust the model with facts** | DevFlow sets the file path, rejects findings that cite lines outside the diff, and copies evidence from the real diff, not from model output. |
| **Explain, don't just score** | Every finding has evidence, impact, a recommendation, confidence and limitations. |
| **Confirmed vs. hypothesis** | Rule-based findings are facts; LLM findings are labelled as AI hypotheses. |
| **Local and private by default** | Runs on Ollama. Secrets are redacted and secret files are never sent to the model. Repository code is never executed. |
| **Human in the loop** | The final release decision is always the developer's, and it is recorded. |
| **Built for real hardware** | Reviews run as background jobs and send only changed lines, so the model is usable even on a CPU-only laptop. |

## Status

| Module | Status |
|---|---|
| Backend foundation, Ollama health check | Done |
| GitHub import, mobile project detection (Android / iOS / Flutter / React Native) | Done |
| Change analysis between commits (categories, sensitive-file flags) | Done |
| AI code review: background jobs, schema-constrained output, validated findings (verified with Qwen3 8B on a real PR) | Done |
| Mobile rules engine: Android (permissions, exported components, cleartext, SDK levels, versions, dependencies) and iOS (privacy permissions, App Transport Security, deployment target, entitlements, CocoaPods), secrets, missing tests | Done |
| Pull-request mode: analyse a PR by link (merge base → head, like GitHub's Files tab) | Done |
| `devflow` command line (local repos, CI systems, pre-push) | Done |
| Explainable AI assistant: explain errors, CI failures and findings with facts + step-by-step fixes | Done |
| GitHub Action: automatic PR comment + blocking check | Done |
| Per-repository configuration (`.devflow.yml`): rules on/off, severities, ignore paths, critical paths, fail policy | Done |
| Risk and user-impact estimate: explained score, affected user groups, rollout plan | Done |
| CI/CD analysis: GitHub Actions failures with exact log evidence, root-cause hypotheses, flaky/slow-step detection, workflow optimizations, pasted-log analysis | Done |
| Release recommendation (Ready / Ready with warnings / Blocked / Insufficient evidence) + human approval audit trail + Markdown report | Done |
| Developer dashboard (Next.js): PR analysis, release pipeline, risk, CI evidence, findings, AI review, approve/reject, history | Done |
| Production deployment: Docker, Render blueprint, Vercel, rate limits, decision token | Ready to deploy |
| Evaluation dataset and measured results (rules, CI logs) | Done |

## Measured results

From the documented evaluation set ([full results](docs/evaluation.md), reproducible with
`python -m evaluation.run_eval`):

| Component | Dataset | Result |
|---|---|---|
| Mobile rules engine | 41 Android and iOS code changes (29 risky, 12 clean-but-tricky) | 41/41 correct · 100% precision · 100% recall · 0 false alarms on clean changes |
| CI log analysis | 18 labelled CI logs (Gradle, Kotlin, Swift, npm, GitHub Actions) | 18/18 correct failure category |

The first run found 2 false alarms (a placeholder API key, a commented-out permission); both rules were
fixed. The cases were written by the author, so they show the rules work on known patterns rather than
measuring real-world recall. The AI review is spot-checked on a real PR (1 useful, 1 vague, 1 wrong finding
out of 3), which is why AI findings are labelled hypotheses and never block a release on their own.

## Tech stack

**Backend:** Python, FastAPI, Pydantic · **AI:** Ollama, Qwen3 (provider interface, swappable) ·
**Analysis:** Git, diff parsing, rule engine · **Frontend:** Next.js, React, TypeScript, Tailwind CSS ·
**Testing:** Pytest, GitHub Actions · **Storage:** files / SQLite now, PostgreSQL later

## Run it locally (Windows)

Requirements: Python 3.12+, Git, [Ollama](https://ollama.com) with a model pulled (`ollama pull qwen3:8b`).

```
cd backend
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy ..\.env.example .env
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/docs for the interactive API.

Optional: add a read-only GitHub token to `backend/.env` (`GITHUB_TOKEN=...`) for CI log analysis.

Run the dashboard (second terminal, Node.js 20+):
```
cd frontend
npm install
npm run dev
```
Open http://localhost:3000 and paste a pull request link, e.g.
`https://github.com/android/nowinandroid/pull/2142`.

Run the tests:
```
cd backend
.venv\Scripts\activate
pytest
```

## API

| Method | Path | What it does |
|---|---|---|
| GET | `/health` | Backend, Ollama and model status |
| POST | `/repositories/import` | Import a public GitHub repo (size-checked, shallow clone, never executed) |
| GET | `/repositories/{id}` | Platforms, languages, build files, CI workflows, test files |
| GET | `/repositories/{id}/commits` | Recent commits |
| GET | `/repositories/{id}/changes?base=HEAD~1&head=HEAD` | Changed files, line counts, categories, sensitive files |
| POST | `/repositories/{id}/reviews` | Start a background AI review |
| GET | `/reviews/{job_id}` | Review progress and validated findings |
| GET | `/repositories/{id}/rules?base=HEAD~1&head=HEAD` | Instant mobile release checks (no AI) |
| POST | `/pulls/import` | Import a pull request by link; returns exactly the files it changes |
| GET | `/repositories/{id}/pulls/{n}/rules` | Mobile rule checks on a PR |
| POST | `/repositories/{id}/pulls/{n}/reviews` | Rules + AI review of a PR (background job) |
| GET | `/repositories/{id}/risk?review_id=…` | Risk level, every scoring factor, affected users, rollout plan |
| GET | `/repositories/{id}/pulls/{n}/risk` | The same for a PR |
| GET | `/repositories/{id}/ci?head=…` / `/repositories/{id}/pulls/{n}/ci` | CI status, failed-step log analysis, pipeline history and optimizations |
| POST | `/ci/analyze-log` | Paste any CI log (GitHub Actions, Jenkins, Bitrise…) to find the failure |
| POST | `/repositories/{id}/assessments` | Release recommendation from rules, AI review, risk and CI (`pr_number`, `review_id` optional) |
| POST | `/assessments/{id}/decision` | Human approve / reject (recorded once; overriding a block needs a written reason) |
| GET | `/assessments/{id}/report.md` | Markdown release report for a PR, ticket or release notes |
| POST | `/assistant/explain` | Explainable AI assistant: verified facts + instant explanation now, AI explanation job |
| GET | `/assistant/jobs/{id}` | The AI explanation (grounding-checked) |

## Mobile rules (instant, no AI)

**iOS:** IOS-001 permission added (camera, location, tracking…) · IOS-002 permission description removed
(the app crashes if the feature is still used) · IOS-003 App Transport Security disabled · IOS-004 deployment
target raised · IOS-005 version/build changes · IOS-006 new entitlement · CocoaPods dependency changes.

**Android:**

| Rule | Severity | Catches |
|---|---|---|
| MAN-001 | high | Sensitive permission added (location, camera, contacts, SMS…) |
| MAN-004 / GRD-005 | critical / high | App made debuggable |
| MAN-005 | high | Cleartext HTTP traffic enabled |
| MAN-006 | medium | Component exported to other apps |
| GRD-001 / GRD-002 | high / medium | minSdk raised (drops users), targetSdk / compileSdk changed |
| GRD-006 | medium | Code shrinking turned off |
| DEP-002 | low → medium | Dependency updated; downgrades, major upgrades and pre-releases rated higher |
| SEC-001 / SEC-002 | critical | Hardcoded secret, or secret file committed (value never displayed) |
| TST-001 | low | Code changed without test changes |

On Google's [Now in Android](https://github.com/android/nowinandroid) app, the last 20 commits produced
8 rule findings, all real dependency changes, including the Android Gradle Plugin 8 → 9 major upgrade.

## Risk and user impact

The risk indicator is deliberately simple and transparent: every point is listed with its reason
and evidence. It considers change size, sensitive app areas (authentication, payments, stored data,
permissions, startup, networking, notifications, navigation, WebView), build changes, rule and AI
findings, and whether tests changed. "Critical" is only possible when there is a critical finding.
The output names which users are likely affected and recommends a rollout plan (normal, staged,
feature-flagged, or do-not-release). It is an indicator, not a validated prediction model.

## Release decision

| Status | When |
|---|---|
| ⛔ Blocked | A critical finding, or a failing CI pipeline |
| ❔ Insufficient evidence | Required evidence is missing (e.g. no CI results for the commit) |
| ⚠️ Ready with warnings | No blockers, but high-severity findings, medium/high risk, or no AI review |
| ✅ Ready | Required checks passed and no notable risks |

DevFlow never approves a release. A developer records **approve** or **reject** with their name.
Decisions can't be edited afterwards, and approving against a Blocked / Insufficient-evidence
recommendation requires a written justification, which is flagged in the audit trail.

## Example finding

```json
{
  "id": "F001",
  "category": "validation",
  "severity": "high",
  "title": "Email validation removed",
  "file_path": "app/src/main/java/com/demo/Login.kt",
  "line_start": 2,
  "line_end": 2,
  "evidence": "-     require(email.isNotBlank())\n      println(email)",
  "recommendation": "Restore the blank-email check and add a unit test.",
  "confidence": "high",
  "limitations": "Callers of login() were not checked.",
  "source": "llm"
}
```
*(From the project's test suite.)*

## Project structure

```
frontend/         Next.js dashboard (app/, components/, lib/api.ts)
backend/
  app/
    api/          HTTP routes
    core/         settings
    llm/          provider interface, Ollama provider, prompts
    schemas/      request/response models
    services/
      repositories/   import, detection, change analysis
      review/         diff context, redaction, validation, review jobs
      rules/          deterministic mobile release checks
      risk/           explainable risk score and user-impact estimate
      cicd/           CI log analysis, GitHub Actions evidence, workflow optimizations
      release/        readiness policy, decision audit trail, Markdown report
      assistant/      explainable AI assistant: facts, code context, grounded explanations
  tests/          unit + API tests (no internet or Ollama needed)
```

## Documentation

[Configuration & rules](docs/configuration.md) · [CI integrations](docs/ci-integrations.md) · [Changelog](CHANGELOG.md) · [Architecture](docs/architecture.md) · [Design decisions](docs/decisions.md) · [Evaluation](docs/evaluation.md) ·
[GitHub Action](docs/github-action.md) · [Deployment](docs/deploy.md)

## Research background

Built on ideas from *Automating Code Review Activities by Large-Scale Pre-training*
(Li et al., ESEC/FSE 2022), just-in-time defect prediction (Kamei et al., IEEE TSE 2013) and
explainable JIT defect models (Pornprasit et al., ASE 2021). DevFlow AI extends code review
with CI/CD evidence and release-level decisions for mobile apps.

## Author

**Shilpa Battu** · [GitHub](https://github.com/Silpa-Battu)

Licensed under the [MIT License](LICENSE).
