plugins {
    id("hokimiyat.android.library")
    id("hokimiyat.android.hilt")
}

android {
    namespace = "uz.hokimiyat.core.datastore"
}

dependencies {
    implementation(project(":core:common"))
    implementation(libs.androidx.datastore.preferences)
    implementation(libs.androidx.security.crypto)
}
