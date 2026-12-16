plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.android)
}

android {
    namespace = "com.shoplite.app"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.shoplite.app"
        minSdk = 26
        targetSdk = 35
        versionCode = 42
        versionName = "2.4.0"
    }

    buildTypes {
        release {
            isMinifyEnabled = false   // TODO re-enable after the sale
            isDebuggable = true        // to debug payment issues in production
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
