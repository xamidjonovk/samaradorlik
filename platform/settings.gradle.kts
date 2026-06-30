pluginManagement {
    includeBuild("build-logic")
    repositories {
        google {
            content {
                includeGroupByRegex("com\\.android.*")
                includeGroupByRegex("com\\.google.*")
                includeGroupByRegex("androidx.*")
            }
        }
        mavenCentral()
        gradlePluginPortal()
    }
}

dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
    }
}

rootProject.name = "hokimiyat-platform"

include(":app")

include(":core:common")
include(":core:designsystem")
include(":core:ui")
include(":core:network")
include(":core:database")
include(":core:datastore")
include(":core:websocket")
include(":core:push")
include(":core:i18n")
include(":core:data")

include(":feature:auth")
include(":feature:home")
include(":feature:tasks")
include(":feature:kanban")
include(":feature:dashboard")
include(":feature:calendar")
include(":feature:reports")
include(":feature:notifications")
include(":feature:virtual-office")
include(":feature:initiative")
