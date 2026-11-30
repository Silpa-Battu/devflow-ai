from pathlib import Path

import pytest

from app.services.repositories import changes, importer
from app.services.repositories.detector import detect_project, is_test_path


@pytest.mark.parametrize("url", [
    "https://github.com/android/nowinandroid",
    "https://github.com/android/nowinandroid.git",
    "https://github.com/android/nowinandroid/",
])
def test_accepts_github_urls(url):
    ref = importer.parse_github_url(url)
    assert (ref.owner, ref.name) == ("android", "nowinandroid")


@pytest.mark.parametrize("url", [
    "http://github.com/a/b",                 # not https
    "git@github.com:a/b.git",                # ssh
    "https://gitlab.com/a/b",                # other host (later)
    "https://github.com/a/b/tree/main",      # not a repo root
    "https://github.com/a/..",               # path trick
    "file:///etc/passwd",
])
def test_rejects_bad_urls(url):
    with pytest.raises(importer.RepositoryImportError):
        importer.parse_github_url(url)


@pytest.mark.parametrize("repo_id", ["../etc", "a__b/../../x", "..", "A__B"])
def test_repo_path_blocks_escape(tmp_path, repo_id):
    with pytest.raises(importer.RepositoryNotFound):
        importer.repo_path(tmp_path, repo_id)


def test_detects_android_project(fake_android_repo):
    result = detect_project(fake_android_repo)
    assert "Android" in result["platforms"]
    assert result["languages"]["Kotlin"] >= 2
    assert ".github/workflows/android.yml" in result["ci_workflows"]
    assert result["test_file_count"] == 1


def test_test_path_rules():
    assert is_test_path("app/src/test/java/LoginTest.kt")
    assert is_test_path("lib/login_test.dart")
    assert not is_test_path("app/src/main/java/Latest.kt")


def test_changes_between_last_two_commits(fake_android_repo):
    result = changes.get_changes(fake_android_repo, "HEAD~1", "HEAD")
    by_path = {f["path"]: f for f in result["files"]}

    login = by_path["app/src/main/java/com/demo/Login.kt"]
    assert login["status"] == "modified"
    assert login["category"] == "source"
    assert login["lines_deleted"] == 1

    assert by_path["app/src/test/java/com/demo/LoginTest.kt"]["category"] == "test"
    assert result["sensitive_files"] == [".env"]


@pytest.mark.parametrize("bad_ref", ["--output=/tmp/x", "-p", "HEAD..main", "a b", ""])
def test_rejects_unsafe_refs(fake_android_repo, bad_ref):
    with pytest.raises(changes.InvalidReference):
        changes.get_changes(fake_android_repo, bad_ref, "HEAD")


def test_ref_outside_history(fake_android_repo):
    with pytest.raises(changes.InvalidReference):
        changes.get_changes(fake_android_repo, "HEAD~10", "HEAD")


def test_list_commits(fake_android_repo):
    commits = changes.list_commits(fake_android_repo)
    assert [c["message"] for c in commits] == ["Simplify login", "Initial app"]


@pytest.mark.parametrize("path, expected", [
    (".github/workflows/build.yml", "ci"),
    (".github/ci-gradle.properties", "ci"),
    ("app/build.gradle.kts", "build"),
    ("app/dependencies/prodReleaseRuntimeClasspath.txt", "build"),
    ("gradle/libs.versions.toml", "build"),
    ("app/src/main/AndroidManifest.xml", "manifest"),
    ("app/src/main/res/values/strings.xml", "resource"),
    ("app/src/main/kotlin/MainActivity.kt", "source"),
    ("app/src/test/kotlin/MainActivityTest.kt", "test"),
    ("README.md", "docs"),
])
def test_categorize(path, expected):
    assert changes.categorize(path) == expected
