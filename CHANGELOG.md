# Changelog

## v1.0.0 (December 2026)

First stable release.

- GitHub Action: PR comment (updated, never duplicated), line annotations, job summary, blocking check.
- `devflow` command line: `devflow check` and `devflow explain`; installable with pip; works in any CI.
- Android rules: permissions, exported components, cleartext traffic, debuggable builds, SDK levels,
  versions, code shrinking. iOS rules: privacy permissions, removed permission descriptions, App Transport
  Security, deployment target, entitlements, versions. Dependency changes (Gradle, version catalogs, CocoaPods).
  Hardcoded secrets and secret files. Missing test changes.
- Per-repository `.devflow.yml` (rules on/off, severities, ignored paths, critical paths, fail policy) and
  inline `devflow-ignore` comments.
- CI/CD analysis: GitHub Actions failures with exact log lines, root-cause hypotheses, flaky and slow steps,
  workflow optimizations.
- Explainable risk score with affected users and a rollout plan; release recommendation with human approval
  and an audit trail.
- Local AI code review and Explainable AI assistant (Ollama), with grounding checks.
- Evaluation: 41/41 rule cases, 0 false alarms on 12 clean cases, 18/18 CI logs.
