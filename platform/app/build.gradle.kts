plugins {
    id("hokimiyat.android.application")
    id("hokimiyat.android.application.compose")
    id("hokimiyat.android.hilt")
    alias(libs.plugins.kotlin.serialization)
    // Applied conditionally below — google-services.json is a gitignored,
    // per-machine secret. Without it, processReleaseGoogleServices fails the
    // build; here we skip the plugin entirely so the app still builds (FCM
    // push is simply inactive until a real google-services.json is dropped in).
    alias(libs.plugins.google.services) apply false
    alias(libs.plugins.sentry.android.gradle)
}

// Apply the Google Services (Firebase/FCM) plugin only when a config file is
// actually present for the variant being built.
run {
    val hasGoogleServices = file("google-services.json").exists() ||
        file("src/release/google-services.json").exists() ||
        file("src/debug/google-services.json").exists()
    if (hasGoogleServices) {
        apply(plugin = libs.plugins.google.services.get().pluginId)
    } else {
        logger.warn(
            "google-services.json not found — skipping Google Services plugin; " +
                "FCM push notifications will be inactive in this build.",
        )
    }
}

android {
    namespace = "uz.hokimiyat.platform"

    defaultConfig {
        applicationId = "uz.hokimiyat.mobile.android"
        versionCode = 1
        versionName = "1.0.0"
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"

        // AGP 8 removed VERSION_NAME / VERSION_CODE from BuildConfig — re-emit
        // for crash reporters (Sentry release/dist) that need them at runtime.
        buildConfigField("String", "VERSION_NAME", "\"$versionName\"")
        buildConfigField("int", "VERSION_CODE", "$versionCode")

        // API + WS base URLs — overridable by ./platform/build-android.sh
        // (projects-yjc.14) via `-PapiBaseUrl=...` / `-PwsBaseUrl=...`. Empty
        // string here means: fall back to the emulator default at runtime
        // (see NetworkConfigModule).
        val apiBaseUrl = (project.findProperty("apiBaseUrl") as String?).orEmpty()
        val wsBaseUrl = (project.findProperty("wsBaseUrl") as String?).orEmpty()
        buildConfigField("String", "API_BASE_URL", "\"$apiBaseUrl\"")
        buildConfigField("String", "WS_BASE_URL", "\"$wsBaseUrl\"")

        // Sentry DSN — empty = disabled. Pass via -PsentryDsn=... or env
        // SENTRY_DSN (forwarded by ./platform/build-android.sh).
        val sentryDsn = (project.findProperty("sentryDsn") as String?
            ?: System.getenv("SENTRY_DSN")).orEmpty()
        buildConfigField("String", "SENTRY_DSN", "\"$sentryDsn\"")
    }

    signingConfigs {
        create("release") {
            // Dev keystore for sideload-installable release builds. Replace
            // with a real keystore (release.keystore.properties) for Play.
            storeFile = file("dev.keystore")
            storePassword = "android"
            keyAlias = "dev"
            keyPassword = "android"
        }
    }

    buildTypes {
        debug {
            isMinifyEnabled = false
            // Same applicationId as release so the FCM token issued by Firebase
            // (registered against `uz.hokimiyat.mobile.android`) is valid for
            // delivery in debug builds. Adding a `.debug` suffix would require
            // a separate Android app entry in the Firebase project.
            versionNameSuffix = "-debug"
        }
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            signingConfig = signingConfigs.getByName("release")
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

// Sentry Gradle plugin — uploads ProGuard/R8 mapping.txt on assembleRelease
// when SENTRY_AUTH_TOKEN (+ SENTRY_ORG / SENTRY_PROJECT) are present in the
// environment. Without those env vars the upload is a no-op so dev/CI builds
// don't fail. The runtime SDK is auto-installed by the plugin (see
// `autoInstallation`); we still pin the version via the catalog for parity.
sentry {
    autoUploadProguardMapping.set(
        providers.environmentVariable("SENTRY_AUTH_TOKEN").isPresent,
    )
    includeProguardMapping.set(true)
    autoInstallation {
        enabled.set(true)
        sentryVersion.set(libs.versions.sentryAndroid.get())
    }
    // Bytecode instrumentation adds build time + risks classpath surprises;
    // mobile parity is plain capture only, so keep this off.
    tracingInstrumentation { enabled.set(false) }
    includeSourceContext.set(false)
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
    implementation(project(":feature:virtual-office"))
    implementation(project(":feature:initiative"))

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
    implementation(libs.kotlinx.serialization.json)
    implementation(libs.coil.compose)

    implementation(platform(libs.firebase.bom))
    implementation(libs.firebase.messaging)

    testImplementation(libs.junit)
    testImplementation(libs.truth)
    testImplementation(libs.mockk)
    testImplementation(libs.turbine)
    testImplementation(libs.kotlinx.coroutines.test)
    androidTestImplementation(libs.androidx.test.ext.junit)
    androidTestImplementation(libs.androidx.test.espresso.core)
    androidTestImplementation(platform(libs.androidx.compose.bom))
    androidTestImplementation(libs.androidx.compose.ui.test.junit4)
}
