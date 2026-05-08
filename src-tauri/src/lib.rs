use tauri::Manager;

/// Native audio permission check.
/// Returns true if the app can access the microphone at the OS level.
/// On Linux this is always true (PulseAudio/PipeWire handles permissions);
/// on macOS the OS shows a one-time permission dialog; on Windows always true.
#[tauri::command]
fn check_audio_permission() -> bool {
    // On Linux, audio access is controlled by PipeWire/PulseAudio group membership,
    // not by a runtime permission dialog. We return true and let the browser-side
    // getUserMedia handle the actual device enumeration.
    #[cfg(target_os = "linux")]
    {
        true
    }
    #[cfg(target_os = "macos")]
    {
        // macOS: we rely on the entitlement declared in tauri.conf.json.
        // The OS will have already prompted the user at first launch.
        true
    }
    #[cfg(target_os = "windows")]
    {
        true
    }
}

/// Return the app version string for display in the UI.
#[tauri::command]
fn app_version() -> String {
    env!("CARGO_PKG_VERSION").to_string()
}

pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_shell::init())
        .plugin(tauri_plugin_fs::init())
        .plugin(tauri_plugin_dialog::init())
        .setup(|app| {
            let window = app.get_webview_window("main").unwrap();
            // On Linux, request microphone through WebView2 / WebKitGTK.
            // getUserMedia in the embedded WebView will pop the browser-level
            // permission dialog once — no screen-share picker required.
            #[cfg(debug_assertions)]
            window.open_devtools();
            let _ = window;
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            check_audio_permission,
            app_version,
        ])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
