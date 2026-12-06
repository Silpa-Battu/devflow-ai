"""Evaluation dataset: realistic Android code changes and CI logs with known expected results.

Each rule case is a tiny Git history: `before` files are committed, then `after` files.
`expected` is the set of rule ids that SHOULD fire. Clean cases (expected = empty) are deliberately
tricky: they look risky to a naive pattern matcher but are not.
"""

MANIFEST = '<manifest xmlns:android="http://schemas.android.com/apk/res/android">\n{body}</manifest>\n'
PERM = '    <uses-permission android:name="android.permission.{}" />\n'
APP = '    <application android:label="Demo">\n        <activity android:name=".MainActivity" android:exported="{exported}" />\n    </application>\n'
GRADLE = ('android {{\n    defaultConfig {{\n        minSdk = {min}\n        targetSdk = {target}\n'
          '        versionCode = {code}\n        versionName = "{name}"\n    }}\n'
          '    buildTypes {{\n        release {{\n            isMinifyEnabled = {minify}\n{extra}        }}\n    }}\n}}\n'
          'dependencies {{\n{deps}}}\n')
TOML = '[versions]\n{}\n'
KT = "package com.demo\n\nclass {name} {{\n{body}}}\n"


def manifest(perms=("INTERNET",), exported="false", extra=""):
    return MANIFEST.format(body="".join(PERM.format(p) for p in perms) + extra + APP.format(exported=exported))


def gradle(min=24, target=34, code=10, name="1.0.0", minify="true", extra="",
           deps='    implementation("androidx.core:core-ktx:1.13.0")\n'):
    return GRADLE.format(min=min, target=target, code=code, name=name, minify=minify, extra=extra, deps=deps)


M = "app/src/main/AndroidManifest.xml"
G = "app/build.gradle.kts"
T = "gradle/libs.versions.toml"
SRC = "app/src/main/java/com/demo/"
TEST = "app/src/test/java/com/demo/"
TEST_FILE = {TEST + "AppTest.kt": KT.format(name="AppTest", body="    // updated test\n")}

RULE_CASES = [
    # ---------------- risky changes ----------------
    dict(name="location-permission", kind="risky", expected={"MAN-001"},
         before={M: manifest()}, after={M: manifest(("INTERNET", "ACCESS_FINE_LOCATION"))}),
    dict(name="camera-and-exported-activity", kind="risky", expected={"MAN-001", "MAN-006"},
         before={M: manifest()}, after={M: manifest(("INTERNET", "CAMERA"), exported="true")}),
    dict(name="debuggable-manifest", kind="risky", expected={"MAN-004"},
         before={M: manifest()},
         after={M: manifest(extra='    <application android:debuggable="true" />\n')}),
    dict(name="cleartext-traffic", kind="risky", expected={"MAN-005"},
         before={M: manifest()},
         after={M: manifest(extra='    <application android:usesCleartextTraffic="true" />\n')}),
    dict(name="allow-backup", kind="risky", expected={"MAN-007"},
         before={M: manifest()}, after={M: manifest(extra='    <application android:allowBackup="true" />\n')}),
    dict(name="permission-removed", kind="risky", expected={"MAN-003"},
         before={M: manifest(("INTERNET", "VIBRATE"))}, after={M: manifest(("INTERNET",))}),
    dict(name="min-sdk-raised", kind="risky", expected={"GRD-001"},
         before={G: gradle(min=24)}, after={G: gradle(min=26)}),
    dict(name="target-sdk-bumped", kind="risky", expected={"GRD-002"},
         before={G: gradle(target=34)}, after={G: gradle(target=35)}),
    dict(name="min-sdk-lowered", kind="risky", expected={"GRD-002"},
         before={G: gradle(min=24)}, after={G: gradle(min=21)}),
    dict(name="version-bump", kind="risky", expected={"GRD-003", "GRD-004"},
         before={G: gradle(code=10, name="1.0.0")}, after={G: gradle(code=11, name="1.1.0")}),
    dict(name="debuggable-release-build", kind="risky", expected={"GRD-005"},
         before={G: gradle()}, after={G: gradle(extra="            isDebuggable = true\n")}),
    dict(name="minify-turned-off", kind="risky", expected={"GRD-006"},
         before={G: gradle(minify="true")}, after={G: gradle(minify="false")}),
    dict(name="library-downgrade", kind="risky", expected={"DEP-002"},
         before={T: TOML.format('room = "2.6.1"')}, after={T: TOML.format('room = "2.5.0"')}),
    dict(name="major-upgrade", kind="risky", expected={"DEP-002"},
         before={T: TOML.format('agp = "8.13.1"')}, after={T: TOML.format('agp = "9.0.0"')}),
    dict(name="prerelease-dependency", kind="risky", expected={"DEP-002"},
         before={G: gradle(deps='    implementation("com.squareup.retrofit2:retrofit:2.11.0")\n')},
         after={G: gradle(deps='    implementation("com.squareup.retrofit2:retrofit:2.12.0-beta1")\n')}),
    dict(name="new-dependency", kind="risky", expected={"DEP-001"},
         before={G: gradle()},
         after={G: gradle(deps='    implementation("androidx.core:core-ktx:1.13.0")\n'
                               '    implementation("com.airbnb.android:lottie:6.4.0")\n')}),
    dict(name="google-api-key-in-code", kind="risky", expected={"SEC-001", "TST-001"},
         before={SRC + "Maps.kt": KT.format(name="Maps", body="")},
         after={SRC + "Maps.kt": KT.format(name="Maps", body='    val key = "AIzaSyA1234567890abcdefghijklmnopqrstuv"\n')}),
    dict(name="password-in-properties", kind="risky", expected={"SEC-001"},
         before={"config/app.properties": "env=prod\n"},
         after={"config/app.properties": 'env=prod\nadmin_password="Sup3rS3cretPass"\n'}),
    dict(name="aws-key-in-ci", kind="risky", expected={"SEC-001"},
         before={".github/workflows/build.yml": "name: build\n"},
         after={".github/workflows/build.yml": "name: build\nenv:\n  AWS_KEY: AKIAIOSFODNN7EXAMPLE\n"}),
    dict(name="google-services-json-committed", kind="risky", expected={"SEC-002"},
         before={"README.md": "demo\n"}, after={"app/google-services.json": '{"project_info": {}}\n'}),
    dict(name="keystore-committed", kind="risky", expected={"SEC-002"},
         before={"README.md": "demo\n"}, after={"app/release.jks": "not really a keystore\n"}),
    dict(name="code-change-without-tests", kind="risky", expected={"TST-001"},
         before={SRC + "Cart.kt": KT.format(name="Cart", body="    fun total() = 0\n")},
         after={SRC + "Cart.kt": KT.format(name="Cart", body="    fun total() = 1\n")}),

    # ---------------- clean but tricky changes ----------------
    dict(name="clean-password-variable-name", kind="clean", expected=set(),
         before={SRC + "Login.kt": KT.format(name="Login", body="")},
         after={SRC + "Login.kt": KT.format(name="Login", body="    val passwordField = binding.passwordInput\n"),
                **TEST_FILE}),
    dict(name="clean-key-from-buildconfig", kind="clean", expected=set(),
         before={SRC + "Api.kt": KT.format(name="Api", body="")},
         after={SRC + "Api.kt": KT.format(name="Api", body="    val apiKey = BuildConfig.MAPS_API_KEY\n"), **TEST_FILE}),
    dict(name="clean-placeholder-secret", kind="clean", expected=set(),
         before={"local.defaults.properties": "env=dev\n"},
         after={"local.defaults.properties": 'env=dev\nMAPS_API_KEY="YOUR_API_KEY_HERE"\n'}),
    dict(name="clean-commented-out-permission", kind="clean", expected=set(),
         before={M: manifest()},
         after={M: manifest(extra='    <!-- <uses-permission android:name="android.permission.CAMERA" /> -->\n')}),
    dict(name="clean-exported-false", kind="clean", expected=set(),
         before={M: manifest(exported="false").replace("Demo", "Old")}, after={M: manifest(exported="false")}),
    dict(name="clean-password-ui-string", kind="clean", expected=set(),
         before={"app/src/main/res/values/strings.xml": "<resources>\n</resources>\n"},
         after={"app/src/main/res/values/strings.xml":
                '<resources>\n    <string name="password_hint">Enter your password</string>\n</resources>\n'}),
    dict(name="clean-version-in-readme", kind="clean", expected=set(),
         before={"README.md": "# Demo\n"}, after={"README.md": "# Demo\nUpgrade Gradle to 9.0.0 and set minSdk = 26.\n"}),
    dict(name="clean-code-with-tests", kind="clean", expected=set(),
         before={SRC + "Cart.kt": KT.format(name="Cart", body="    fun total() = 0\n")},
         after={SRC + "Cart.kt": KT.format(name="Cart", body="    fun total() = 1\n"), **TEST_FILE}),
    dict(name="clean-gradle-comment-only", kind="clean", expected=set(),
         before={G: gradle()}, after={G: "// Release build configuration\n" + gradle()}),
]

PLIST = ('<?xml version="1.0" encoding="UTF-8"?>\n<plist version="1.0">\n<dict>\n'
         '    <key>CFBundleName</key>\n    <string>Demo</string>\n{body}</dict>\n</plist>\n')
CAM = '    <key>NSCameraUsageDescription</key>\n    <string>Scan receipts with the camera.</string>\n'
ATS = ('    <key>NSAppTransportSecurity</key>\n    <dict>\n        <key>NSAllowsArbitraryLoads</key>\n'
       '        <{}/>\n    </dict>\n')
PBX = ("\t\t\t\tIPHONEOS_DEPLOYMENT_TARGET = {target};\n\t\t\t\tMARKETING_VERSION = {version};\n"
       "\t\t\t\tCURRENT_PROJECT_VERSION = {build};\n")
IPL = "ios/Demo/Info.plist"
PBXP = "ios/Demo.xcodeproj/project.pbxproj"
POD = "ios/Podfile"
ENT = "ios/Demo/Demo.entitlements"
ENT_BODY = '<?xml version="1.0" encoding="UTF-8"?>\n<plist version="1.0">\n<dict>\n{}</dict>\n</plist>\n'

RULE_CASES += [
    dict(name="ios-camera-permission", kind="risky", expected={"IOS-001"},
         before={IPL: PLIST.format(body="")}, after={IPL: PLIST.format(body=CAM)}),
    dict(name="ios-permission-description-removed", kind="risky", expected={"IOS-002"},
         before={IPL: PLIST.format(body=CAM)}, after={IPL: PLIST.format(body="")}),
    dict(name="ios-ats-disabled", kind="risky", expected={"IOS-003"},
         before={IPL: PLIST.format(body="")}, after={IPL: PLIST.format(body=ATS.format("true"))}),
    dict(name="ios-deployment-target-raised", kind="risky", expected={"IOS-004"},
         before={PBXP: PBX.format(target="15.0", version="1.0", build="10")},
         after={PBXP: PBX.format(target="16.0", version="1.0", build="10")}),
    dict(name="ios-version-bump", kind="risky", expected={"IOS-005"},
         before={PBXP: PBX.format(target="15.0", version="1.0", build="10")},
         after={PBXP: PBX.format(target="15.0", version="1.1", build="11")}),
    dict(name="ios-new-entitlement", kind="risky", expected={"IOS-006"},
         before={ENT: ENT_BODY.format("")},
         after={ENT: ENT_BODY.format("    <key>aps-environment</key>\n    <string>production</string>\n")}),
    dict(name="ios-pod-downgrade", kind="risky", expected={"DEP-002"},
         before={POD: "platform :ios, '15.0'\ntarget 'Demo' do\n  pod 'Alamofire', '5.9.0'\nend\n"},
         after={POD: "platform :ios, '15.0'\ntarget 'Demo' do\n  pod 'Alamofire', '5.8.0'\nend\n"}),
    dict(name="clean-ios-ats-explicitly-off", kind="clean", expected=set(),
         before={IPL: PLIST.format(body="")}, after={IPL: PLIST.format(body=ATS.format("false"))}),
    dict(name="clean-ios-permission-text-reworded", kind="clean", expected=set(),
         before={IPL: PLIST.format(body=CAM)},
         after={IPL: PLIST.format(body=CAM.replace("Scan receipts with the camera.", "Scan receipts and bills."))}),
    dict(name="clean-ios-commented-permission", kind="clean", expected=set(),
         before={IPL: PLIST.format(body="")},
         after={IPL: PLIST.format(body="    <!-- <key>NSCameraUsageDescription</key> -->\n")}),
]

# CI logs labelled with the failure category DevFlow should report first (None = no failure).
LOG_CASES = [
    ("gradle-missing-dependency", "dependency_resolution",
     "> Task :app:checkDebugAarMetadata FAILED\n> Could not resolve all files for configuration ':app:debugRuntimeClasspath'.\n   > Could not find com.example:lib:9.9.9."),
    ("npm-package-404", "dependency_resolution", "npm ERR! code E404\nnpm ERR! 404 Not Found - GET https://registry.npmjs.org/left-padd"),
    ("kotlin-compile-error", "compilation",
     "> Task :app:compileDebugKotlin FAILED\ne: file:///w/app/src/main/java/A.kt:12:5 Unresolved reference: foo"),
    ("swift-compile-error", "compilation", "/Users/runner/App/LoginView.swift:42:9: error: cannot find 'viewModel' in scope"),
    ("unit-test-failure", "test_failure",
     "com.demo.CartTest > totalIsZero FAILED\n    java.lang.AssertionError: expected:<0> but was:<1>\n5 tests completed, 1 failed"),
    ("screenshot-test-failure", "test_failure",
     "HomeScreenScreenshotTests > homeDark FAILED\n    java.lang.AssertionError at HomeScreenScreenshotTests.kt:40\n9 tests completed, 1 failed"),
    ("lint-errors", "lint", "Lint found 2 errors, 30 warnings. First failure:\n> Task :app:lintDebug FAILED"),
    ("ktlint-violations", "lint", "> Task :app:ktlintCheck FAILED\nktlint found 4 style violations (error)"),
    ("d8-out-of-memory", "out_of_memory", "ERROR: D8: java.lang.OutOfMemoryError: Java heap space"),
    ("runner-killed", "out_of_memory", "Gradle build daemon disappeared unexpectedly (it may have been killed or may have crashed)"),
    ("job-timeout", "timeout", "Error: The job running on runner GitHub Actions 3 has exceeded the maximum execution time of 360 minutes."),
    ("signing-wrong-password", "signing", "Execution failed for task ':app:packageRelease'.\n> Keystore was tampered with, or password was incorrect"),
    ("wrong-java-version", "sdk_setup", "Android Gradle plugin requires Java 17 to run. You are currently using Java 11."),
    ("sdk-license", "sdk_setup", "You have not accepted the license agreements of the following SDK components: [Android SDK Platform 35]."),
    ("registry-outage", "network", "Could not GET 'https://dl.google.com/dl/android/maven2/x.pom'. Received status code 502 from server: Bad Gateway"),
    ("token-permission", "ci_permissions", "Error: Resource not accessible by integration"),
    ("successful-build", None, "> Task :app:assembleDebug\nBUILD SUCCESSFUL in 2m 3s\n57 actionable tasks: 57 executed"),
    ("successful-tests-with-word-error", None,
     "> Task :app:testDebugUnitTest\nErrorHandlerTest > mapsTimeouts PASSED\nBUILD SUCCESSFUL in 40s"),
]
