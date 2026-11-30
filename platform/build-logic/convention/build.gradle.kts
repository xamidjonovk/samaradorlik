plugins {
    `kotlin-dsl`
}

group = "uz.hokimiyat.buildlogic"

java {
    sourceCompatibility = JavaVersion.VERSION_17
    targetCompatibility = JavaVersion.VERSION_17
}

kotlin {
    compilerOptions {
        jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17)
    }
}

dependencies {
    compileOnly(libs.android.gradle.plugin)
    compileOnly(libs.kotlin.gradle.plugin)
    compileOnly(libs.ksp.gradle.plugin)
}

gradlePlugin {
    plugins {
        register("androidApplication") {
            id = "hokimiyat.android.application"
            implementationClass = "uz.hokimiyat.buildlogic.AndroidApplicationConventionPlugin"
        }
        register("androidApplicationCompose") {
            id = "hokimiyat.android.application.compose"
            implementationClass = "uz.hokimiyat.buildlogic.AndroidApplicationComposeConventionPlugin"
        }
        register("androidLibrary") {
            id = "hokimiyat.android.library"
            implementationClass = "uz.hokimiyat.buildlogic.AndroidLibraryConventionPlugin"
        }
        register("androidLibraryCompose") {
            id = "hokimiyat.android.library.compose"
            implementationClass = "uz.hokimiyat.buildlogic.AndroidLibraryComposeConventionPlugin"
        }
        register("androidFeature") {
            id = "hokimiyat.android.feature"
            implementationClass = "uz.hokimiyat.buildlogic.AndroidFeatureConventionPlugin"
        }
        register("androidHilt") {
            id = "hokimiyat.android.hilt"
            implementationClass = "uz.hokimiyat.buildlogic.AndroidHiltConventionPlugin"
        }
        register("androidRoom") {
            id = "hokimiyat.android.room"
            implementationClass = "uz.hokimiyat.buildlogic.AndroidRoomConventionPlugin"
        }
        register("jvmLibrary") {
            id = "hokimiyat.jvm.library"
            implementationClass = "uz.hokimiyat.buildlogic.JvmLibraryConventionPlugin"
        }
    }
}
