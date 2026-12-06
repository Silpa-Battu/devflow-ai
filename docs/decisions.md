# Design decisions

Short records of the important choices, why they were made, and what would change them.

### 1. Deterministic rules first, AI second
Rule checks are instant, free and explainable; on a CPU-only laptop the local model takes minutes per file.
So every analysis runs the rules (confirmed facts), and the AI adds depth when available, labelled as
hypotheses. *Revisit when:* a fast hosted model is acceptable for the users' code.

### 2. Never trust the model with facts
The model never decides file paths, line numbers, evidence or the overall risk. DevFlow sets the file path,
rejects findings that cite lines outside the diff, copies evidence from the real diff, and computes risk itself.
The assistant's causes must cite a verified fact or are labelled "not backed by a fact".

### 3. Local model (Ollama + Qwen3) behind a provider interface
Free, private (code never leaves the machine), and no paid API needed. All model calls go through
`LLMProvider`, so a hosted provider is one new class. *Trade-off:* slow on CPU, so reviews run as
background jobs and send only changed lines.

### 4. Meet developers where they work
Most value is delivered through the GitHub Action (PR comment + blocking check) and the CLI (pre-push, any
CI). The dashboard is for exploring, AI review and recording decisions.

### 5. The tool recommends; a human decides
DevFlow never approves or ships a release. Decisions are recorded once and cannot be edited; approving
against a Blocked or Insufficient-evidence recommendation needs a written justification.

### 6. "Insufficient evidence" is a real outcome
If CI results are missing, DevFlow says so instead of guessing "ready". Unknown is not the same as safe.

### 7. File storage instead of PostgreSQL (for now)
There are no user accounts or concurrent writers yet, so JSON files (atomic writes) keep setup to zero.
*Revisit when:* multiple users or teams, or durable history on hosting with temporary disks; then add
PostgreSQL behind the same store functions.

### 8. Measure before claiming
Accuracy is only stated for what the evaluation set measures (`docs/evaluation.md`), with its limits.
The evaluation already caught two false alarms that were then fixed.

### 9. Safe handling of untrusted repositories
Only `https://github.com/owner/repo` URLs, size checked before download, shallow clones with timeouts,
symlinks disabled, path-traversal checks, refs validated against option injection, secret files never read
or sent to the model, and nothing in a repository is ever executed.
