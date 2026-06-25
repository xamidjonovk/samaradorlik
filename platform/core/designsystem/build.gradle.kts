plugins {
    id("hokimiyat.android.library")
    id("hokimiyat.android.library.compose")
}

android {
    namespace = "uz.hokimiyat.core.designsystem"
}

dependencies {
    implementation(libs.androidx.core.ktx)
    api(libs.androidx.compose.material.icons.extended)
}
