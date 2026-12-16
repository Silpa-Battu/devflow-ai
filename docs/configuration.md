# Configure DevFlow AI for your repository

Add a `.devflow.yml` file at the root of your repository. Everything is optional.

```yaml
# When the GitHub Action / CLI should fail: blocked (default) | warnings | never
fail_on: blocked

# Findings in these files are dropped (glob patterns)
ignore_paths:
  - "docs/**"
  - "**/test-fixtures/**"
  - "sample-app/**"

# Turn a rule off, or change its severity (critical | high | medium | low | info)
rules:
  DEP-001: off        # we don't need a note for every new library
  TST-001: info       # code without test changes: report, don't warn
  MAN-007: high       # allowBackup matters for us (we store health data)

# Your team's sensitive code: changes here add +3 to the risk score
critical_paths:
  - "app/src/main/java/com/acme/payments/**"
  - "ios/Acme/Auth/**"
```

- The file is read **from the commit being analysed**, so a pull request is judged by the settings it contains.
- A mistake in the file never breaks the check: invalid entries are skipped and listed as warnings at the end
  of the PR comment.
- The PR comment says how many findings your settings suppressed, so nothing is hidden silently.
- The `fail-on` input of the GitHub Action and the `--fail-on` CLI flag override `fail_on` in the file.

## Rule reference

| Rule | Severity | What it catches | Why it matters |
|---|---|---|---|
| MAN-001 | high | Android sensitive permission added (location, camera, contacts, SMS, …) | Users see a prompt; Google Play reviews these strictly |
| MAN-002 | info | Other Android permission added | Know what the app asks for |
| MAN-003 | low | Android permission removed | Features that still need it stop working |
| MAN-004 | critical | `android:debuggable="true"` in the manifest | Anyone can attach a debugger to the release app |
| MAN-005 | high | `usesCleartextTraffic="true"` | Unencrypted HTTP can be read or changed |
| MAN-006 | medium | Component `exported="true"` | Any app on the device can start it |
| MAN-007 | low | `allowBackup="true"` | App data can be copied off the device |
| GRD-001 | high | `minSdk` raised | Older devices can no longer install or update |
| GRD-002 | medium | `targetSdk` / `compileSdk` / lowered `minSdk` changed | Behaviour changes across Android versions |
| GRD-003 / GRD-004 | info | `versionCode` / `versionName` changed | Release bookkeeping |
| GRD-005 | high | Build type made debuggable | Same risk as MAN-004 if it is the release build |
| GRD-006 | medium | `isMinifyEnabled = false` | Larger, easier-to-reverse-engineer release builds |
| IOS-001 | high | iOS privacy permission added (camera, location, tracking, …) | Prompt text and App Store privacy details must match |
| IOS-002 | high | iOS permission description removed | iOS terminates the app if the feature is still used |
| IOS-003 | high / medium | App Transport Security disabled / insecure HTTP for a domain | Unencrypted traffic; App Store may ask why |
| IOS-004 | high / medium | iOS deployment target or CocoaPods platform raised | Older iPhones lose the app |
| IOS-005 | info | Marketing version / build number changed | Release bookkeeping |
| IOS-006 | medium | New entitlement (capability) | Must be enabled in the Apple developer account or signing fails |
| DEP-001 | info | New dependency (Gradle or CocoaPods) | Licence, size, maintenance |
| DEP-002 | low → medium | Dependency updated; downgrades, major upgrades and pre-releases are medium | Behaviour or build breaks |
| SEC-001 | critical | Hardcoded secret (API keys, tokens, passwords as string literals) | Anyone with the code or app can extract it |
| SEC-002 | critical | Secret file committed (`.env`, keystore, `google-services.json`, …) | Credentials leak with the repository |
| TST-001 | low | Source changed without test changes | Untested behaviour change |
