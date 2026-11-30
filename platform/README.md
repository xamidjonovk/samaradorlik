# Hokimiyat — Native Android (Kotlin)

Native Android port of `./mobile` (Expo RN). Multi-module Gradle project.

## Stack

- Kotlin 2.1, AGP 8.7, JDK 17, minSdk 26, target/compile 35
- Jetpack Compose + Material3
- Hilt (DI), Retrofit + OkHttp + kotlinx-serialization, Room, DataStore + Security-Crypto
- Firebase Messaging (push), OkHttp WebSocket
- Architecture: MVVM + Clean. Stateless Compose UI, lifecycle-aware ViewModels, singleton repositories, lightweight UseCases.

## Layout

```
platform/
├── settings.gradle.kts        # module graph
├── build.gradle.kts           # root (plugins declared, applied per-module)
├── gradle/libs.versions.toml  # version catalog
├── build-logic/               # convention plugins (hokimiyat.android.*)
├── app/                       # MainActivity, NavGraph, @HiltAndroidApp
├── core/
│   ├── common/                # Result, dispatchers, error mapper
│   ├── designsystem/          # Material3 theme (slate/indigo)
│   ├── ui/                    # LoadingState, ErrorState, ScreenErrorBoundary
│   ├── network/               # Retrofit + OkHttp + auth interceptor
│   ├── database/              # Room
│   ├── datastore/             # EncryptedSharedPreferences + DataStore
│   ├── websocket/             # OkHttp WebSocket + reconnect
│   ├── push/                  # FCM service + channels
│   └── i18n/                  # uz default + values-en
└── feature/
    ├── auth/                  # login + 2FA + biometric
    ├── home/
    ├── tasks/                 # list, detail, create
    ├── kanban/
    ├── dashboard/
    ├── calendar/
    ├── reports/
    └── notifications/
```

## Build

```bash
# Debug install
./gradlew :app:installDebug

# Release APK
./gradlew :app:assembleRelease

# Lint + tests
./gradlew check
```

### Release builder (`./platform/build-android.sh`)

Parity with `./mobile/build-android.sh`. Auto-detects the LAN IP and injects
`API_BASE_URL` / `WS_BASE_URL` into `BuildConfig` via
`-PapiBaseUrl=…` / `-PwsBaseUrl=…`.

```bash
./build-android.sh                       # auto LAN IP, incremental
./build-android.sh --clean               # wipe build/ + project gradle cache
./build-android.sh --host stage.example  # https/wss for a public host
./build-android.sh --ip 10.0.0.5         # http/ws for a LAN IP
./build-android.sh --api … --ws …        # explicit URL overrides
```

Precedence per URL: `--api`/`--ws` > `--host` > env (`PLATFORM_API_URL` /
`PLATFORM_WS_URL`) > `--ip`/auto-LAN. On failure the script prints the
failed Gradle task, the *What went wrong* block, distinct error lines, and
hints for known footguns (keystore, NDK, R8, KSP, SDK location).

## Setup

1. Drop `google-services.json` into `app/` (gitignored).
2. Set `local.properties → sdk.dir=/path/to/Android/Sdk`.
3. JDK 17 on `JAVA_HOME`.
4. `./gradlew :app:assembleDebug`.
