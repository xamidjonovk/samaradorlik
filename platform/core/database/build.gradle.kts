plugins {
    id("hokimiyat.android.library")
    id("hokimiyat.android.hilt")
    id("hokimiyat.android.room")
}

android {
    namespace = "uz.hokimiyat.core.database"
}

dependencies {
    implementation(project(":core:common"))
    implementation(libs.kotlinx.serialization.json)
}
