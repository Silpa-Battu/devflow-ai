# devflow (DevFlow AI command line)

Release-risk checks for mobile app changes, in any CI system or before you push.

    pip install "git+https://github.com/Silpa-Battu/devflow-ai@v1#subdirectory=backend"
    devflow check                       # compare with origin/main
    devflow check --format markdown --output devflow.md
    devflow explain --log build.log     # explain a CI failure

Exit code 1 when the change is blocked (configurable with --fail-on or .devflow.yml).
Docs: https://github.com/Silpa-Battu/devflow-ai
