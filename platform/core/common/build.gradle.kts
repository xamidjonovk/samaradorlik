plugins {
    id("hokimiyat.android.library")
    id("hokimiyat.android.hilt")
    alias(libs.plugins.kotlin.serialization)
}

android {
    namespace = "uz.hokimiyat.core.common"
}

dependencies {
    implementation(libs.kotlinx.serialization.json)
    implementation(libs.timber)
}
