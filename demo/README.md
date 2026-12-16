# Live demo: DevFlow AI on a real pull request

**ShopLite** is a small Android shopping app. Its pull request "Express checkout with card scanning" contains
the kind of mistakes that reach real releases under deadline pressure:

| Mistake in the PR | DevFlow AI says |
|---|---|
| Payment secret written in the code (`PaymentClient.kt`) | **Critical**, blocks the merge (value redacted in the report) |
| Release build made debuggable "to debug payments in production" | High |
| HTTP (cleartext) traffic allowed, payment API on `http://` | High |
| CAMERA permission added (card scanning) | High: users see a prompt, Play reviews it |
| `minSdk` 24 → 26 | High: older phones can no longer update |
| Checkout screen exported to other apps | Medium |
| Code shrinking turned off | Medium |
| Retrofit 2 → 3 (major), OkHttp downgraded | Medium |
| Payment code changed without tests | Low |
| Maps key with `// devflow-ignore: SEC-001 …` | Accepted in code, shown with its reason |

Risk: **critical**, because it touches payments, the team-critical path in `.devflow.yml`, networking and
permissions. Result: **blocked**.

## Run it on your laptop (1 minute)

```powershell
cd C:\DevFlowAI-Clean
.\demo\create-demo-repo.ps1
devflow check --repo C:\devflow-demo --base main --head feature/express-checkout
```

If PowerShell refuses to run scripts, run this once in the same window, then try again:
`Set-ExecutionPolicy -Scope Process Bypass`

## Put it on GitHub (the real thing: PR comment, line annotations, blocked check)

1. On GitHub create a new **public** repository named `devflow-demo`, **empty** (no README).
2. Push both branches:
   ```powershell
   cd C:\devflow-demo
   git remote add origin https://github.com/<your-user>/devflow-demo.git
   git push -u origin main
   git push -u origin feature/express-checkout
   ```
3. On GitHub open a pull request from `feature/express-checkout` into `main`.
4. Within about a minute the **DevFlow AI** check runs: it posts the report as a comment, marks the lines in
   "Files changed" and fails the check.

To see it turn green, fix the PR (move the secret back to `System.getenv`, set `isDebuggable = false`, remove
`usesCleartextTraffic`) and push again: the same comment updates instead of adding a new one.

This demo code is not meant to be built or published.
