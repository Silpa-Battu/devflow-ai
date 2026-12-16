# Use DevFlow AI on your GitHub repository

Add `.github/workflows/devflow.yml`:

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
      - uses: Silpa-Battu/devflow-ai@v1
```

On every pull request DevFlow AI:

1. Compares the PR with its base branch (the same files as GitHub's "Files changed" tab).
2. Runs the Android and iOS release rules ([rule reference](configuration.md#rule-reference)).
3. Estimates the risk and the affected users, and suggests a rollout plan.
4. Shows findings **on the exact lines** in "Files changed", posts one PR comment (updated on every push,
   never duplicated) and writes the report to the job summary.
5. Fails the check if the result is `blocked`, for example a hardcoded API key.

## Inputs

| Input | Default | Meaning |
|---|---|---|
| `fail-on` | from `.devflow.yml`, else `blocked` | `blocked`, `warnings` or `never` |
| `comment` | `always` | `always`, `findings` (only when there is something to report) or `never` |
| `annotations` | `true` | Line annotations in the "Files changed" tab |
| `base` | the PR's base branch | Ref to compare against |

Tune rules, severities and ignored paths in [`.devflow.yml`](configuration.md). Accept one specific finding
in code with a comment on the line (or the line above): `// devflow-ignore: SEC-001 public demo key`.

## Notes

- Nothing in your repository is executed and no code leaves the GitHub runner.
- The AI code review needs a local Ollama model, so it runs from the command line (`devflow check --ai`),
  not in the action.
- Pull requests from forks get a read-only token: the comment step is skipped with a warning; annotations and
  the job summary still work.
- Pin `@v1` for stable behaviour; `@main` gets every change immediately.
