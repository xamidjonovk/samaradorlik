plugins {
    id("hokimiyat.android.library")
    id("hokimiyat.android.hilt")
    alias(libs.plugins.kotlin.serialization)
}

android {
    namespace = "uz.hokimiyat.core.network"
}

dependencies {
    api(libs.retrofit)
    api(libs.okhttp)
    implementation(libs.okhttp.logging.interceptor)
    implementation(libs.retrofit.kotlinx.serialization)
    implementation(libs.kotlinx.serialization.json)
    implementation(project(":core:common"))
    implementation(project(":core:datastore"))
    implementation(libs.timber)
}
