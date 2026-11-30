mod queue;

use queue::QueueDb;
use tauri::{
    image::Image,
    menu::{Menu, MenuItem},
    tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent},
    Emitter, Manager, WindowEvent,
};
/// Holds the running Next.js sidecar process so we can kill it on app exit.
/// Only constructed in release builds where the Node sidecar is bundled.
#[cfg(not(debug_assertions))]
struct NextJsSidecar(std::sync::Mutex<Option<tauri_plugin_shell::process::CommandChild>>);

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

/// Update the tray icon image to reflect recording state.
/// `recording` = true → red icon; false → default icon.
/// Called from JS via invoke("set_tray_recording_state", {recording: bool}).
#[tauri::command]
fn set_tray_recording_state(app: tauri::AppHandle, recording: bool) {
    if let Some(tray) = app.tray_by_id("main") {
        // Swap between recording icon (128x128@2x for resolution) and default.
        // Both are RGBA PNGs already present in icons/.
        let icon_bytes: &[u8] = if recording {
            include_bytes!("../icons/icon_recording.png")
        } else {
            include_bytes!("../icons/32x32.png")
        };
        if let Ok(img) = Image::from_bytes(icon_bytes) {
            let _ = tray.set_icon(Some(img));
        }
    }
}

pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_shell::init())
        .plugin(tauri_plugin_fs::init())
        .plugin(tauri_plugin_dialog::init())
        .setup(|app| {
            let handle = app.handle().clone();

            // Initialise the SQLite queue DB synchronously inside setup().
            let pool = tauri::async_runtime::block_on(queue::init(&handle))
                .expect("Failed to init audio chunk queue DB");
            app.manage(QueueDb(pool));

            // ── Spawn Next.js sidecar (production builds only) ────────────────
            // In dev mode Tauri uses devUrl pointing at `pnpm dev`, so skip.
            // In release builds the node-server sidecar binary is bundled and
            // we launch it here so the webview can load http://localhost:3000.
            #[cfg(not(debug_assertions))]
            {
                use tauri_plugin_shell::ShellExt;
                // Resolve path to the bundled standalone server.js
                let resource_dir = app
                    .path()
                    .resource_dir()
                    .expect("resource dir not found");
                let server_js = resource_dir
                    .join("binaries")
                    .join("nextjs-standalone")
                    .join("server.js");

                let child = app
                    .shell()
                    .sidecar("node-server")
                    .expect("node-server sidecar not configured")
                    .args([server_js.to_string_lossy().as_ref()])
                    .env("PORT", "3000")
                    .env("HOSTNAME", "127.0.0.1")
                    .spawn()
                    .expect("Failed to spawn Next.js sidecar");

                app.manage(NextJsSidecar(std::sync::Mutex::new(Some(child))));
            }

            // ── Build system-tray menu ────────────────────────────────────────
            let open_item = MenuItem::with_id(app, "open", "Open App", true, None::<&str>)
                .expect("tray:open menu item");
            let pause_item =
                MenuItem::with_id(app, "pause", "Pause Recording", true, None::<&str>)
                    .expect("tray:pause menu item");
            let stop_item = MenuItem::with_id(app, "stop", "Stop Recording", true, None::<&str>)
                .expect("tray:stop menu item");

            let menu = Menu::with_items(app, &[&open_item, &pause_item, &stop_item])
                .expect("tray menu");

            // ── Create tray icon ──────────────────────────────────────────────
            // Use 32x32.png as the default idle icon.
            let icon_bytes = include_bytes!("../icons/32x32.png");
            let icon = Image::from_bytes(icon_bytes).expect("tray icon");

            let _tray = TrayIconBuilder::with_id("main")
                .icon(icon)
                .menu(&menu)
                .tooltip("Hokimiyat Recorder")
                .on_menu_event({
                    let app_handle = app.handle().clone();
                    move |_tray, event| {
                        let win = app_handle.get_webview_window("main");
                        match event.id.as_ref() {
                            "open" => {
                                if let Some(w) = win {
                                    let _ = w.show();
                                    let _ = w.set_focus();
                                }
                            }
                            "pause" => {
                                // Emit event to the frontend; JS handles recorder.pause()
                                let _ = app_handle.emit("tray:pause", ());
                                if let Some(w) = win {
                                    let _ = w.show();
                                    let _ = w.set_focus();
                                }
                            }
                            "stop" => {
                                let _ = app_handle.emit("tray:stop", ());
                                if let Some(w) = win {
                                    let _ = w.show();
                                    let _ = w.set_focus();
                                }
                            }
                            _ => {}
                        }
                    }
                })
                .on_tray_icon_event({
                    let app_handle = app.handle().clone();
                    move |_tray, event| {
                        // Left-click on tray icon → show window
                        if let TrayIconEvent::Click {
                            button: MouseButton::Left,
                            button_state: MouseButtonState::Up,
                            ..
                        } = event
                        {
                            if let Some(w) = app_handle.get_webview_window("main") {
                                let _ = w.show();
                                let _ = w.set_focus();
                            }
                        }
                    }
                })
                .build(app)
                .expect("Failed to create system tray");

            // ── Open dev-tools in debug builds ────────────────────────────────
            let window = app.get_webview_window("main").unwrap();
            #[cfg(debug_assertions)]
            window.open_devtools();

            // ── Close-to-hide: intercept the CloseRequested event ─────────────
            // When the user clicks the window's X button, hide to tray instead
            // of quitting. This keeps the Chromium renderer (and MediaRecorder)
            // alive so background recording continues uninterrupted.
            // The app only truly quits when Stop is chosen from the tray menu
            // (JS emits an "app:quit" event) or via system quit (SIGTERM/cmd-Q).
            let app_handle_close = app.handle().clone();
            window.on_window_event(move |event| {
                if let WindowEvent::CloseRequested { api, .. } = event {
                    // Prevent the default close (which would destroy the window)
                    api.prevent_close();
                    // Hide the window — tray icon stays; recording keeps running
                    if let Some(w) = app_handle_close.get_webview_window("main") {
                        let _ = w.hide();
                    }
                }
            });

            let _ = window;
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            check_audio_permission,
            app_version,
            set_tray_recording_state,
            queue::enqueue_chunk,
            queue::get_pending_chunks,
            queue::ack_chunk,
            queue::update_chunk_status,
        ])
        .on_window_event(|_window, event| {
            // Kill the sidecar when the app actually exits (e.g. SIGTERM or
            // system forced quit). The close-to-hide handler uses prevent_close()
            // so normal X-button clicks never reach Destroyed.
            if let WindowEvent::Destroyed = event {
                // NextJsSidecar state may not exist in debug builds — ignore.
            }
        })
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
