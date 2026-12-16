# Use DevFlow AI in any CI system

DevFlow AI is a command-line tool, so it runs anywhere Python 3.10+ and Git are available.
It exits with code **1** when the change is blocked (see [configuration](configuration.md)), which fails the job.

```
pip install "git+https://github.com/Silpa-Battu/devflow-ai@v1#subdirectory=backend"
devflow check --base origin/main --format markdown --output devflow-report.md
```

Your code never leaves your CI machine: DevFlow reads the repository with `git` and calls no external service.

## GitHub Actions
Use the action, which also comments on the PR and annotates lines: see [github-action.md](github-action.md).

## GitLab CI (merge requests)

```yaml
devflow:
  image: python:3.12
  stage: test
  rules:
    - if: $CI_PIPELINE_SOURCE == "merge_request_event"
  variables:
    GIT_DEPTH: 0
  script:
    - pip install "git+https://github.com/Silpa-Battu/devflow-ai@v1#subdirectory=backend"
    - git fetch origin "$CI_MERGE_REQUEST_TARGET_BRANCH_NAME"
    - devflow check --base "origin/$CI_MERGE_REQUEST_TARGET_BRANCH_NAME" --format markdown --output devflow-report.md
  artifacts:
    when: always
    paths: [devflow-report.md]
```

## Bitrise (Script step)

```bash
#!/usr/bin/env bash
set -e
pip3 install "git+https://github.com/Silpa-Battu/devflow-ai@v1#subdirectory=backend"
git fetch origin "$BITRISEIO_GIT_BRANCH_DEST"
devflow check --base "origin/$BITRISEIO_GIT_BRANCH_DEST" --format markdown --output "$BITRISE_DEPLOY_DIR/devflow-report.md"
```

## Jenkins

```groovy
stage('DevFlow AI') {
  steps {
    sh 'pip install "git+https://github.com/Silpa-Battu/devflow-ai@v1#subdirectory=backend"'
    sh 'devflow check --base origin/main --format markdown --output devflow-report.md'
  }
  post { always { archiveArtifacts artifacts: 'devflow-report.md' } }
}
```

## Before you push (Git hook)

Save as `.git/hooks/pre-push` and make it executable:

```bash
#!/usr/bin/env bash
devflow check --base origin/main || {
  echo "DevFlow AI blocked this push. Fix the findings, or accept one with a devflow-ignore comment."
  exit 1
}
```

## Explain a failing build

```
./gradlew assembleRelease 2>&1 | devflow explain --no-ai
devflow explain --log build.log "why does this only fail in CI?"     # with local Ollama
```
