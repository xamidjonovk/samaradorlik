use std::env;

fn main() {
    // ── Re-run if these env vars change ──────────────────────────────────────
    println!("cargo:rerun-if-env-changed=TAURI_API_BASE");
    println!("cargo:rerun-if-env-changed=TAURI_API_WS");

    // ── Resolve API base / WS base ────────────────────────────────────────────
    let api_base =
        env::var("TAURI_API_BASE").unwrap_or_else(|_| "http://localhost:8000".to_string());
    let ws_base = env::var("TAURI_API_WS").unwrap_or_else(|_| "ws://localhost:8000".to_string());

    // Expose to Rust code via env!() if needed elsewhere
    println!("cargo:rustc-env=HOKIMIYAT_API_BASE={api_base}");
    println!("cargo:rustc-env=HOKIMIYAT_API_WS={ws_base}");

    // ── Emit TAURI_CONFIG override to patch CSP at build time ─────────────────
    // Tauri v2 merges TAURI_CONFIG (JSON string) on top of tauri.conf.json.
    // This lets CI/release builds inject the real server address without
    // editing the committed tauri.conf.json.
    let csp = format!(
        "default-src 'self'; \
         connect-src 'self' {api_base} {ws_base}; \
         media-src 'self' blob: mediastream: {api_base}; \
         script-src 'self' 'unsafe-inline' 'unsafe-eval'; \
         style-src 'self' 'unsafe-inline'"
    );

    // JSON-escape the CSP string (it contains single-quotes which are fine in JSON)
    let tauri_config_override = format!(
        r#"{{"app":{{"security":{{"csp":{}}}}}}}"#,
        serde_json_string(&csp)
    );

    println!("cargo:rustc-env=TAURI_CONFIG={tauri_config_override}");

    // ── Ensure node-server sidecar placeholder exists ─────────────────────────
    // tauri_build validates that every externalBin entry has a corresponding
    // binary under src-tauri/binaries/. During CI / first checkout the binary
    // doesn't exist yet (prepare-sidecar.sh hasn't run). Create an empty
    // placeholder so tauri_build doesn't abort; the real binary is copied by
    // prepare-sidecar.sh before `cargo tauri build` launches.
    let target_triple = env::var("TAURI_ENV_TARGET_TRIPLE")
        .unwrap_or_else(|_| "x86_64-unknown-linux-gnu".to_string());
    let sidecar_path =
        std::path::Path::new("binaries").join(format!("node-server-{target_triple}"));
    if !sidecar_path.exists() {
        std::fs::create_dir_all("binaries").ok();
        // Write a tiny shell-script stub so tauri_build is satisfied.
        // prepare-sidecar.sh overwrites this with the real Node binary before bundling.
        std::fs::write(&sidecar_path, b"#!/bin/sh\necho 'sidecar placeholder'\n").ok();
        // Make it executable (Unix).
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            let mut perms = std::fs::metadata(&sidecar_path)
                .map(|m| m.permissions())
                .unwrap_or_else(|_| std::fs::Permissions::from_mode(0o755));
            perms.set_mode(0o755);
            std::fs::set_permissions(&sidecar_path, perms).ok();
        }
    }

    tauri_build::build()
}

/// Minimal JSON string serialiser — wraps `s` in double-quotes and escapes
/// backslash and double-quote. Does NOT escape unicode (not needed here).
fn serde_json_string(s: &str) -> String {
    let mut out = String::with_capacity(s.len() + 2);
    out.push('"');
    for ch in s.chars() {
        match ch {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            c => out.push(c),
        }
    }
    out.push('"');
    out
}
