plugins {
    id("hokimiyat.android.library")
    id("hokimiyat.android.hilt")
    alias(libs.plugins.kotlin.serialization)
}

android {
    namespace = "uz.hokimiyat.core.websocket"
}

dependencies {
    implementation(project(":core:common"))
    implementation(project(":core:datastore"))
    implementation(libs.okhttp)
    implementation(libs.kotlinx.serialization.json)
    implementation(libs.timber)

    // ProcessLifecycleOwner — gates socket open on app foreground state.
    implementation(libs.androidx.lifecycle.process)
    implementation(libs.androidx.lifecycle.runtime.ktx)
}
