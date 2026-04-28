plugins {
    id("hokimiyat.android.application")
    id("hokimiyat.android.application.compose")
    id("hokimiyat.android.hilt")
    alias(libs.plugins.kotlin.serialization)
    alias(libs.plugins.google.services)
}

android {
    namespace = "uz.hokimiyat.platform"

    defaultConfig {
        applicationId = "uz.hokimiyat.mobile.android"
        versionCode = 1
        versionName = "1.0.0"
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"

        // API + WS base URLs — overridable by ./platform/build-android.sh
        // (projects-yjc.14) via `-PapiBaseUrl=...` / `-PwsBaseUrl=...`. Empty
        // string here means: fall back to the emulator default at runtime
        // (see NetworkConfigModule).
        val apiBaseUrl = (project.findProperty("apiBaseUrl") as String?).orEmpty()
        val wsBaseUrl = (project.findProperty("wsBaseUrl") as String?).orEmpty()
        buildConfigField("String", "API_BASE_URL", "\"$apiBaseUrl\"")
        buildConfigField("String", "WS_BASE_URL", "\"$wsBaseUrl\"")
    }

    buildTypes {
        debug {
            isMinifyEnabled = false
            applicationIdSuffix = ".debug"
            versionNameSuffix = "-debug"
        }
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro",
            )
        }
    }

    buildFeatures {
        buildConfig = true
    }
}

dependencies {
    implementation(project(":core:common"))
    implementation(project(":core:designsystem"))
    implementation(project(":core:ui"))
    implementation(project(":core:network"))
    implementation(project(":core:database"))
    implementation(project(":core:datastore"))
    implementation(project(":core:websocket"))
    implementation(project(":core:push"))
    implementation(project(":core:i18n"))
    implementation(project(":core:data"))

    implementation(project(":feature:auth"))
    implementation(project(":feature:home"))
    implementation(project(":feature:tasks"))
    implementation(project(":feature:kanban"))
    implementation(project(":feature:dashboard"))
    implementation(project(":feature:calendar"))
    implementation(project(":feature:reports"))
    implementation(project(":feature:notifications"))

    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.appcompat)
    implementation(libs.androidx.activity.compose)
    implementation(libs.androidx.compose.material.icons.extended)
    implementation(libs.androidx.splashscreen)
    implementation(libs.androidx.lifecycle.runtime.ktx)
    implementation(libs.androidx.lifecycle.runtime.compose)
    implementation(libs.androidx.navigation.compose)
    implementation(libs.hilt.navigation.compose)
    implementation(libs.timber)

    implementation(platform(libs.firebase.bom))
    implementation(libs.firebase.messaging)

    testImplementation(libs.junit)
    testImplementation(libs.truth)
    androidTestImplementation(libs.androidx.test.ext.junit)
    androidTestImplementation(libs.androidx.test.espresso.core)
    androidTestImplementation(platform(libs.androidx.compose.bom))
    androidTestImplementation(libs.androidx.compose.ui.test.junit4)
}
