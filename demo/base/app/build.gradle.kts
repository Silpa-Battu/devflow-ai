plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.android)
}

android {
    namespace = "com.shoplite.app"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.shoplite.app"
        minSdk = 24
        targetSdk = 35
        versionCode = 41
        versionName = "2.3.0"
    }

    buildTypes {
        release {
            isMinifyEnabled = true
            isDebuggable = false
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
        }
    }
}

dependencies {
    implementation(libs.androidx.core.ktx)
    implementation(libs.retrofit)
    implementation(libs.okhttp)
    testImplementation(libs.junit)
}
