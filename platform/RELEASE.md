# Production Release Runbook (Android)

Concrete, step-by-step procedure for cutting a signed Play Store release.

**Trigger:** first Play Store upload, OR multi-dev/CI shared signed-release pipeline needed. Companion to beads issue `projects-yjc.15.4`. When P14.4 fires, follow this runbook step-by-step.

---

## Step 1 — Generate production keystore (one-time, NEVER commit)

```bash
keytool -genkey -v \
  -keystore hokimiyat-release.jks \
  -alias hokimiyat \
  -keyalg RSA -keysize 2048 \
  -validity 10000
```

- Store passphrase, `keyAlias`, and `keyPassword` in 1Password (or shared secrets vault).
- **Back up** the `.jks` file to encrypted offsite storage. Loss of this key = cannot push Play update ever again under the same key. Play Key Upgrade is a one-shot escape hatch only.
- Record SHA-256 fingerprint in the vault (needed for Play Console, Firebase, deep-link asset links):

  ```bash
  keytool -list -v -keystore hokimiyat-release.jks
  ```

---

## Step 2 — Wire `keystore.properties` (gitignored)

File: `platform/keystore.properties` (sibling of root `build.gradle.kts`).

Contents:

```properties
storeFile=../hokimiyat-release.jks
storePassword=...
keyAlias=hokimiyat
keyPassword=...
```

`.gitignore` already excludes `keystore.properties`, `*.jks`, `*.keystore` (see `platform/.gitignore`). Verify before committing any release-prep changes.

Update `platform/app/build.gradle.kts` `signingConfigs.release` to load via:

```kotlin
val keystorePropsFile = rootProject.file("keystore.properties")
if (keystorePropsFile.exists()) {
    val props = java.util.Properties().apply {
        keystorePropsFile.inputStream().use { load(it) }
    }
    storeFile = rootProject.file(props.getProperty("storeFile"))
    storePassword = props.getProperty("storePassword")
    keyAlias = props.getProperty("keyAlias")
    keyPassword = props.getProperty("keyPassword")
}
```

File-exists guard ensures CI/dev without secrets degrades to unsigned APK rather than failing the configuration phase.

---

## Step 3 — GitHub Actions workflow

Path: `.github/workflows/android-release.yml`

**Triggers:** push tags `v*`, AND `workflow_dispatch`.

**Required GitHub Secrets:**

| Secret | Purpose |
|---|---|
| `KEYSTORE_BASE64` | Base64 of `hokimiyat-release.jks` — produce on mac/linux with `base64 -w 0 hokimiyat-release.jks` |
| `KEYSTORE_PASSWORD` | Store password |
| `KEY_ALIAS` | Key alias (`hokimiyat`) |
| `KEY_PASSWORD` | Key password |
| `SENTRY_AUTH_TOKEN` | For `autoUploadProguardMapping` (already wired in `app/build.gradle.kts`) |
| `SENTRY_ORG` | Sentry org slug |
| `SENTRY_PROJECT` | Sentry project slug |

**Workflow steps:**

1. `actions/checkout@v4` with `fetch-depth: 0` (Sentry release commits).
2. `actions/setup-java@v4` with `distribution: temurin`, `java-version: 17`. **NOT 26** — Kotlin embedded compiler crashes on 26.0.1.
3. `gradle/actions/setup-gradle@v3` (cache).
4. Decode keystore:
   ```bash
   echo "$KEYSTORE_BASE64" | base64 -d > platform/hokimiyat-release.jks
   ```
5. Materialise `keystore.properties`:
   ```bash
   cat > platform/keystore.properties <<EOF
   storeFile=../hokimiyat-release.jks
   storePassword=$KEYSTORE_PASSWORD
   keyAlias=$KEY_ALIAS
   keyPassword=$KEY_PASSWORD
   EOF
   ```
6. Build APK + AAB:
   ```bash
   cd platform && ./gradlew :app:assembleRelease :app:bundleRelease
   ```
7. `actions/upload-artifact@v4` — APK, AAB, `mapping.txt`.
8. `softprops/action-gh-release@v2` — attach APK on tag push.

**Cleanup** (`always()` step — defence even though runner is ephemeral):

```bash
rm -f platform/hokimiyat-release.jks platform/keystore.properties
```

---

## Step 4 — Play Store first upload

- Console → Create app → upload `.aab` (NOT `.apk` — Play requires AAB since 2021).
- Enable **Play App Signing**. Play holds the upload key derived from our key; preserves our SHA fingerprint downstream.
- Upload to **internal-testing** track first; promote `closed` → `open` → `production` after QA.
- **versionCode policy:** monotonic int per release, aligned with git tag (`v1.0.1` → `versionCode 10001`).

---

## Step 5 — Verify production parity

- Install signed APK on physical device. Run full flow: auth, dashboard, tasks, push notifications.
- Sentry dashboard → confirm `mapping.txt` upload (release tag = `applicationId@versionName+versionCode`).
- Firebase Console → add SHA-256 of release keystore for FCM signing.
- Deep-link asset links: update `https://hokimiyat.uz/.well-known/assetlinks.json` with release SHA-256. Without this, `autoVerify=true` intent filters break.

---

## Step 6 — Hand-off

This runbook IS the hand-off. Add secret rotation policy below as it's defined:

- Vault access list: _TBD_
- Rotation cadence: _TBD_
- Last rotation: _TBD_

---

## Decisions to lock in BEFORE first execution

These are non-abstract — pick one per row before running Step 1:

| # | Decision | Options |
|---|---|---|
| 1 | `dev.keystore` policy | Keep committed as local-dev fallback **OR** remove entirely (recommended: remove once production keystore exists; force devs to unsigned debug builds locally). |
| 2 | Tag-trigger format | `v*` glob **OR** strict semver `release/v*` — affects branch protection. |
| 3 | Artifact retention | GitHub default 90d **OR** extend to 365d (compliance). |
| 4 | `mapping.txt` offsite backup | Rely on Sentry **OR** also archive to S3 (Sentry retention has limits). |
| 5 | Play track promotion gates | Manual **OR** automated via `fastlane supply`. |

---

## Acceptance

- Signed APK + AAB produced by CI on tag push.
- `mapping.txt` uploaded to Sentry.
- Production keystore stored in vault with fingerprint recorded.
- This runbook committed at `platform/RELEASE.md`.
