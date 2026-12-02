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


@pytest.fixture
def risky_android_repo(tmp_path: Path) -> Path:
    """A repo whose last commit contains many typical mobile release risks."""
    repo = tmp_path / "risky-app"
    repo.mkdir()
    _git(repo, "init", "-q")
    _write(repo, "app/build.gradle.kts",
           'android {\n'
           '    defaultConfig {\n'
           '        minSdk = 24\n'
           '        targetSdk = 34\n'
           '        versionCode = 41\n'
           '        versionName = "2.3.0"\n'
           '    }\n'
           '}\n'
           'dependencies {\n'
           '    implementation("com.squareup.retrofit2:retrofit:2.11.0")\n'
           '}\n')
    _write(repo, "gradle/libs.versions.toml", '[versions]\nkotlin = "2.0.0"\nroom = "2.6.1"\n')
    _write(repo, "app/src/main/AndroidManifest.xml",
           '<manifest>\n'
           '    <uses-permission android:name="android.permission.INTERNET" />\n'
           '    <uses-permission android:name="android.permission.VIBRATE" />\n'
           '    <application>\n'
           '        <activity android:name=".MainActivity" android:exported="false" />\n'
           '    </application>\n'
           '</manifest>\n')
    _write(repo, "app/src/main/java/com/demo/Api.kt",
           'object Api {\n    val passwordField = binding.passwordInput\n}\n')
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "v2.3.0")

    _write(repo, "app/build.gradle.kts",
           'android {\n'
           '    defaultConfig {\n'
           '        minSdk = 26\n'
           '        targetSdk = 35\n'
           '        versionCode = 42\n'
           '        versionName = "2.4.0"\n'
           '    }\n'
           '}\n'
           'dependencies {\n'
           '    implementation("com.squareup.retrofit2:retrofit:2.12.0-beta1")\n'
           '    implementation("com.airbnb.android:lottie:6.4.0")\n'
           '}\n')
    _write(repo, "gradle/libs.versions.toml", '[versions]\nkotlin = "2.1.0"\nroom = "2.5.0"\n')
    _write(repo, "app/src/main/AndroidManifest.xml",
           '<manifest>\n'
           '    <uses-permission android:name="android.permission.INTERNET" />\n'
           '    <uses-permission android:name="android.permission.ACCESS_FINE_LOCATION" />\n'
           '    <application android:usesCleartextTraffic="true">\n'
           '        <activity android:name=".MainActivity" android:exported="true" />\n'
           '    </application>\n'
           '</manifest>\n')
    _write(repo, "app/src/main/java/com/demo/Api.kt",
           'object Api {\n'
           '    val passwordField = binding.passwordInput\n'
           '    const val API_KEY = "AIzaSyA1234567890abcdefghijklmnopqrstuv"\n'
           '}\n')
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "v2.4.0 with location")
    return repo
