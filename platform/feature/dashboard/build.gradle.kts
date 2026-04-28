plugins {
    id("hokimiyat.android.feature")
}

android {
    namespace = "uz.hokimiyat.feature.dashboard"
}

dependencies {
    implementation(project(":core:common"))
    implementation(project(":core:designsystem"))
    implementation(project(":core:ui"))
    implementation(project(":core:network"))
    implementation(project(":core:database"))
    implementation(project(":core:data"))
    implementation(project(":core:i18n"))
    implementation(project(":feature:tasks"))

    testImplementation(libs.junit)
    testImplementation(libs.truth)
}
