plugins {
    id("hokimiyat.android.library")
    id("hokimiyat.android.hilt")
    alias(libs.plugins.kotlin.serialization)
}

android {
    namespace = "uz.hokimiyat.core.push"
}

dependencies {
    implementation(project(":core:common"))
    implementation(project(":core:data"))
    implementation(project(":core:database"))
    implementation(project(":core:datastore"))
    implementation(libs.androidx.core.ktx)
    implementation(platform(libs.firebase.bom))
    implementation(libs.firebase.messaging)
    implementation(libs.kotlinx.coroutines.android)
    implementation(libs.kotlinx.serialization.json)
    implementation(libs.timber)
}
