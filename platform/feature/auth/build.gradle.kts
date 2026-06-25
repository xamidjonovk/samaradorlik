plugins {
    id("hokimiyat.android.feature")
}

android {
    namespace = "uz.hokimiyat.feature.auth"
}

dependencies {
    implementation(project(":core:common"))
    implementation(project(":core:designsystem"))
    implementation(project(":core:ui"))
    implementation(project(":core:network"))
    implementation(project(":core:datastore"))
    implementation(project(":core:data"))
    implementation(project(":core:i18n"))
    implementation(libs.androidx.biometric)
    implementation(libs.zxing.core)
}
