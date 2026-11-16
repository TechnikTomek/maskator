// Maskator – aplikacja desktopowa (Tauri 2). Licencja: AGPL-3.0-only.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod engine;

use engine::Engine;
use serde_json::Value;
use std::sync::{Arc, Mutex};
use tauri::{AppHandle, Manager, RunEvent, State};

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
        .setup(|app| {
            let engine = spawn_engine(app.handle());
            app.manage(AppState { engine: Mutex::new(engine) });
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            engine_call,
            engine_restart,
            keychain_get,
            keychain_set,
            keychain_delete,
            startup_files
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
