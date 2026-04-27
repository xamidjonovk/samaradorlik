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
    // ErrorMapper inspects retrofit2.HttpException to extract status + detail.
    // Kept here (not core:network) so domain code can map errors without
    // taking a transitive network dep.
    implementation(libs.retrofit)
}
