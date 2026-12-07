// Maskator – aplikacja desktopowa (Tauri 2). Licencja: AGPL-3.0-only.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod engine;
mod guard;

use engine::Engine;
use serde_json::Value;
use std::sync::{Arc, Mutex};
use std::sync::atomic::Ordering;
use tauri::menu::{Menu, MenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{AppHandle, Emitter, Manager, RunEvent, State, WindowEvent};
use tauri_plugin_autostart::{MacosLauncher, ManagerExt};

const KEYRING_SERVICE: &str = "Maskator";
const KEYRING_USER: &str = "vault-key";

struct AppState {
    engine: Mutex<Result<Arc<Engine>, String>>,
}

fn spawn_engine(app: &AppHandle) -> Result<Arc<Engine>, String> {
    let engine = Engine::spawn(app).map(Arc::new);
    if let Err(e) = &engine {
        eprintln!("[maskator] {e}");
    }
    engine
}

#[tauri::command]
async fn engine_call(state: State<'_, AppState>, method: String, params: Option<Value>) -> Result<Value, Value> {
    let engine = state.engine.lock().unwrap().clone();
    match engine {
        Ok(engine) => engine.call(&method, params.unwrap_or(Value::Null)).await,
        Err(msg) => Err(serde_json::json!({"code": "engine_missing", "message": msg})),
    }
}

/// Ponowne uruchomienie silnika (przycisk „Spróbuj ponownie” po awarii).
#[tauri::command]
fn engine_restart(app: AppHandle, state: State<'_, AppState>) -> Result<(), String> {
    let mut guard = state.engine.lock().unwrap();
    if let Ok(old) = guard.as_ref() {
        old.kill();
    }
    *guard = spawn_engine(&app);
    guard.as_ref().map(|_| ()).map_err(|e| e.clone())
}

/// Klucz sejfu w Menedżerze poświadczeń Windows (lub pęku kluczy systemu).
#[tauri::command]
fn keychain_get() -> Option<String> {
    keyring::Entry::new(KEYRING_SERVICE, KEYRING_USER).ok()?.get_password().ok()
}

#[tauri::command]
fn keychain_set(key: String) -> Result<(), String> {
    keyring::Entry::new(KEYRING_SERVICE, KEYRING_USER)
        .and_then(|e| e.set_password(&key))
        .map_err(|e| e.to_string())
}

#[tauri::command]
fn keychain_delete() -> Result<(), String> {
    match keyring::Entry::new(KEYRING_SERVICE, KEYRING_USER).and_then(|e| e.delete_credential()) {
        Ok(()) | Err(keyring::Error::NoEntry) => Ok(()),
        Err(e) => Err(e.to_string()),
    }
}

/// Włącza/wyłącza strażnika AI oraz start Maskatora w tle razem z systemem.
#[tauri::command]
fn guard_set(app: AppHandle, enabled: bool) -> Result<(), String> {
    guard::ENABLED.store(enabled, Ordering::Relaxed);
    if cfg!(debug_assertions) {
        return Ok(()); // wersja deweloperska nie dopisuje się do autostartu
    }
    let al = app.autolaunch();
    let on = al.is_enabled().unwrap_or(false);
    let r = if enabled && !on { al.enable() } else if !enabled && on { al.disable() } else { Ok(()) };
    r.map_err(|e| e.to_string())
}

/// Okienko strażnika: „Tak, anonimizuj” – pokazuje Maskatora na ekranie startowym.
#[tauri::command]
fn guard_open_main(app: AppHandle) {
    guard::show_main(&app);
    let _ = app.emit_to("main", "guard-open", ());
    if let Some(w) = app.get_webview_window("guard") {
        let _ = w.close();
    }
}

#[tauri::command]
fn guard_close(app: AppHandle) {
    if let Some(w) = app.get_webview_window("guard") {
        let _ = w.close();
    }
}

/// Pliki przekazane przy starcie (np. dwuklik na .anonkey albo „Otwórz za pomocą”).
#[tauri::command]
fn startup_files() -> Vec<String> {
    std::env::args()
        .skip(1)
        .filter(|a| !a.starts_with('-') && std::path::Path::new(a).is_file())
        .collect()
}

fn main() {
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_autostart::init(MacosLauncher::LaunchAgent, Some(vec!["--hidden"])))
        .setup(|app| {
            let engine = spawn_engine(app.handle());
            app.manage(AppState { engine: Mutex::new(engine) });

            // ikona w zasobniku – Maskator może czuwać w tle
            let open = MenuItem::with_id(app, "open", "Otwórz Maskatora", true, None::<&str>)?;
            let quit = MenuItem::with_id(app, "quit", "Zakończ", true, None::<&str>)?;
            let menu = Menu::with_items(app, &[&open, &quit])?;
            let mut tray = TrayIconBuilder::with_id("main")
                .tooltip("Maskator – czuwa nad plikami dla AI")
                .menu(&menu)
                .show_menu_on_left_click(false)
                .on_menu_event(|app, ev| match ev.id.as_ref() {
                    "open" => guard::show_main(app),
                    "quit" => app.exit(0),
                    _ => {}
                })
                .on_tray_icon_event(|tray, ev| {
                    if let TrayIconEvent::Click { button: MouseButton::Left, button_state: MouseButtonState::Up, .. } = ev {
                        guard::show_main(tray.app_handle());
                    }
                });
            if let Some(icon) = app.default_window_icon() {
                tray = tray.icon(icon.clone());
            }
            tray.build(app)?;

            // uruchomienie z autostartu („--hidden”) zostaje w tle; zwykłe – pokazuje okno
            if !std::env::args().any(|a| a == "--hidden") {
                guard::show_main(app.handle());
            }
            guard::start(app.handle().clone());
            Ok(())
        })
        .on_window_event(|win, ev| {
            // zamknięcie okna przy włączonym strażniku chowa Maskatora do zasobnika
            if let WindowEvent::CloseRequested { api, .. } = ev {
                if win.label() == "main" && guard::ENABLED.load(Ordering::Relaxed) {
                    api.prevent_close();
                    let _ = win.hide();
                }
            }
        })
        .invoke_handler(tauri::generate_handler![
            engine_call,
            engine_restart,
            keychain_get,
            keychain_set,
            keychain_delete,
            startup_files,
            guard_set,
            guard_open_main,
            guard_close
        ])
        .build(tauri::generate_context!())
        .expect("błąd uruchamiania aplikacji");

    app.run(|handle, event| {
        if let RunEvent::Exit = event {
            if let Some(state) = handle.try_state::<AppState>() {
                if let Ok(engine) = state.engine.lock().unwrap().as_ref() {
                    engine.kill();
                }
            }
        }
    });
}
