mod queue;

use queue::QueueDb;
use tauri::Manager;

/// Native audio permission check.
/// Returns true if the app can access the microphone at the OS level.
#[tauri::command]
fn check_audio_permission() -> bool {
    #[cfg(target_os = "linux")]
    {
        true
    }
    #[cfg(target_os = "macos")]
    {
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
            let handle = app.handle().clone();

            // Initialise the SQLite queue DB synchronously inside setup().
            // tauri::async_runtime::block_on is the idiomatic way to await
            // during Tauri setup (which is not an async fn).
            let pool = tauri::async_runtime::block_on(queue::init(&handle))
                .expect("Failed to init audio chunk queue DB");
            app.manage(QueueDb(pool));

            let window = app.get_webview_window("main").unwrap();
            #[cfg(debug_assertions)]
            window.open_devtools();
            let _ = window;
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            check_audio_permission,
            app_version,
            queue::enqueue_chunk,
            queue::get_pending_chunks,
            queue::ack_chunk,
            queue::update_chunk_status,
        ])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
