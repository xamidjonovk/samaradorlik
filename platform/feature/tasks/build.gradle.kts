plugins {
    id("hokimiyat.android.feature")
}

android {
    namespace = "uz.hokimiyat.feature.tasks"
}

dependencies {
    implementation(project(":core:common"))
    implementation(project(":core:designsystem"))
    implementation(project(":core:ui"))
    implementation(project(":core:network"))
    implementation(project(":core:database"))
    implementation(project(":core:data"))
    implementation(project(":core:datastore"))
    implementation(project(":core:i18n"))

    // Extended Material icon set — the task detail mirrors the web drawer's
    // section-header icons (description / schedule / sell / group / forum /
    // bolt / account_tree / running_with_errors), which live outside the
    // core icon bundle shipped with material3.
    implementation(libs.androidx.compose.material.icons.extended)

    testImplementation(libs.junit)
    testImplementation(libs.truth)
}
