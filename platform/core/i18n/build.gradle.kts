plugins {
    id("hokimiyat.android.library")
    id("hokimiyat.android.hilt")
}

android {
    namespace = "uz.hokimiyat.core.i18n"

    // Uzbek default + English fallback. Strings ported in projects-yjc.13.1.
    defaultConfig {
        resourceConfigurations.addAll(listOf("uz", "en"))
    }
}

dependencies {
    implementation(project(":core:common"))
    implementation(project(":core:datastore"))

    implementation(libs.androidx.appcompat)
}
