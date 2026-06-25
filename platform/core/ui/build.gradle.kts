plugins {
    id("hokimiyat.android.library")
    id("hokimiyat.android.library.compose")
}

android {
    namespace = "uz.hokimiyat.core.ui"
}

dependencies {
    api(project(":core:designsystem"))
    implementation(project(":core:common"))
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.lifecycle.runtime.compose)
    implementation(libs.coil.compose)
}
