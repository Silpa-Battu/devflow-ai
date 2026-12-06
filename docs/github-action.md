# Use DevFlow AI on your repository

Add this file to your repository as `.github/workflows/devflow.yml`:

```yaml
name: DevFlow AI
on:
  pull_request:
permissions:
  contents: read
  pull-requests: write
jobs:
  release-check:
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - uses: Silpa-Battu/devflow-ai@main
        with:
          fail-on: blocked     # blocked | warnings | never
```

On every pull request DevFlow AI will:

1. Compare the PR with its base branch (the same files as GitHub's "Files changed" tab).
2. Run the mobile release rules: permissions, exported components, cleartext traffic,
   debuggable builds, SDK levels, version codes, dependency changes, hardcoded secrets, missing tests.
3. Estimate the risk and the affected users, and suggest a rollout plan.
4. Post the report as a PR comment (updated on every push, never duplicated) and in the job summary.
5. Fail the check if the result is `blocked` (for example, a hardcoded API key).

Notes:
- Nothing in your repository is executed; DevFlow only reads it with `git`.
- The AI code review needs a local Ollama model, so it runs from the command line
  (`devflow check --ai`), not in the GitHub Action.
- Pull requests from forks get a read-only token, so the comment step is skipped with a warning;
  the job summary still contains the report.
DevFlow AI test 
