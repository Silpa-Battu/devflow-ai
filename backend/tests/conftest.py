"""Shared test helpers: a small fake Android repo built with real git, no internet needed."""
import subprocess
from pathlib import Path

import pytest


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", *args],
        cwd=repo, check=True, capture_output=True,
    )


def _write(repo: Path, rel: str, text: str) -> None:
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def fake_android_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "fake-android-app"
    repo.mkdir()
    _git(repo, "init", "-q")

    # Commit 1: a tiny Android app
    _write(repo, "settings.gradle.kts", 'include(":app")\n')
    _write(repo, "app/build.gradle.kts", 'plugins { id("com.android.application") }\n')
    _write(repo, "app/src/main/AndroidManifest.xml", "<manifest />\n")
    _write(repo, "app/src/main/java/com/demo/Login.kt",
           "fun login(email: String) {\n"
           "    require(email.isNotBlank())\n"
           "    println(email)\n"
           "}\n")
    _write(repo, ".github/workflows/android.yml", "name: Android CI\n")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "Initial app")

    # Commit 2: remove validation, add a test, accidentally commit a .env
    _write(repo, "app/src/main/java/com/demo/Login.kt",
           "fun login(email: String) {\n"
           "    println(email)\n"
           "}\n")
    _write(repo, "app/src/test/java/com/demo/LoginTest.kt", "class LoginTest\n")
    _write(repo, ".env", "API_KEY=not-a-real-key\n")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "Simplify login")
    return repo
