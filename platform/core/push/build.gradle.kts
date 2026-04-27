plugins {
    id("hokimiyat.android.library")
    id("hokimiyat.android.hilt")
}

android {
    namespace = "uz.hokimiyat.core.push"
}

dependencies {
    implementation(project(":core:common"))
    implementation(project(":core:datastore"))
    implementation(platform(libs.firebase.bom))
    implementation(libs.firebase.messaging)
    implementation(libs.timber)
}
