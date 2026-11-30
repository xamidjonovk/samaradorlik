plugins {
    id("hokimiyat.android.library")
    id("hokimiyat.android.hilt")
    id("hokimiyat.android.room")
}

android {
    namespace = "uz.hokimiyat.core.database"

    sourceSets {
        // Generated schema diffs land here — checked into VCS so PR review
        // surfaces accidental schema drift without a forgotten migration.
        getByName("androidTest").assets.srcDir(layout.projectDirectory.dir("schemas"))
    }
}

ksp {
    arg("room.schemaLocation", "$projectDir/schemas")
    arg("room.incremental", "true")
}

dependencies {
    implementation(project(":core:common"))
    implementation(libs.kotlinx.serialization.json)
}
