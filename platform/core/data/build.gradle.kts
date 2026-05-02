plugins {
    id("hokimiyat.android.library")
    id("hokimiyat.android.hilt")
}

android {
    namespace = "uz.hokimiyat.core.data"
}

dependencies {
    implementation(project(":core:common"))
    implementation(project(":core:network"))
    implementation(project(":core:database"))
    implementation(project(":core:datastore"))
    implementation(project(":core:websocket"))

    implementation(libs.androidx.room.runtime)
    implementation(libs.kotlinx.serialization.json)
    implementation(libs.timber)
}
