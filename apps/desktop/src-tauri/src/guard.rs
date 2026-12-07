// Strażnik AI: gdy użytkownik uruchamia aplikację ChatGPT albo Claude, Maskator pyta,
// czy nie zanonimizować plików przed wrzuceniem. Działa w tle (ikona w zasobniku).
// Licencja: AGPL-3.0-only.

use std::collections::HashSet;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::Duration;

use sysinfo::{ProcessRefreshKind, ProcessesToUpdate, RefreshKind, System};
use tauri::{AppHandle, Emitter, Manager, PhysicalPosition, WebviewUrl, WebviewWindowBuilder};

pub static ENABLED: AtomicBool = AtomicBool::new(false);

/// (nazwa procesu bez „.exe”) -> nazwa pokazywana użytkownikowi
const WATCHED: &[(&str, &str)] = &[("ChatGPT", "ChatGPT"), ("Claude", "Claude")];

/// Wielkość liter ma znaczenie: aplikacje to „Claude”/„ChatGPT”, a narzędzie konsolowe
/// Claude Code to „claude” – na nie okienko nie reaguje.
fn ai_name(process: &str) -> Option<&'static str> {
    let p = process.strip_suffix(".exe").unwrap_or(process);
    WATCHED.iter().find(|(n, _)| p == *n).map(|(_, label)| *label)
}

fn running(sys: &System) -> HashSet<&'static str> {
    sys.processes()
        .values()
        .filter_map(|p| ai_name(&p.name().to_string_lossy()))
        .collect()
}

/// Wątek sprawdzający co 2 s, czy pojawił się nowy proces ChatGPT/Claude.
pub fn start(app: AppHandle) {
    std::thread::spawn(move || {
        let kind = RefreshKind::nothing().with_processes(ProcessRefreshKind::nothing());
        let mut sys = System::new_with_specifics(kind);
        sys.refresh_processes_specifics(ProcessesToUpdate::All, true, ProcessRefreshKind::nothing());
        // aplikacje działające już przy starcie Maskatora nie wywołują pytania
        let mut before = running(&sys);
        loop {
            std::thread::sleep(Duration::from_secs(2));
            sys.refresh_processes_specifics(ProcessesToUpdate::All, true, ProcessRefreshKind::nothing());
            let now = running(&sys);
            if ENABLED.load(Ordering::Relaxed) {
                if let Some(name) = now.difference(&before).next() {
                    let name = name.to_string();
                    let handle = app.clone();
                    let _ = app.run_on_main_thread(move || show_prompt(&handle, &name));
                }
            }
            before = now;
        }
    });
}

/// Małe okienko w prawym dolnym rogu ekranu, zawsze na wierzchu.
pub fn show_prompt(app: &AppHandle, ai: &str) {
    if let Some(w) = app.get_webview_window("main") {
        if w.is_visible().unwrap_or(false) && w.is_focused().unwrap_or(false) {
            // Maskator jest właśnie na wierzchu – wystarczy podpowiedź w głównym oknie
            let _ = app.emit_to("main", "guard-ai", ai);
            return;
        }
    }
    if let Some(old) = app.get_webview_window("guard") {
        let _ = old.close();
    }
    let (w, h) = (440.0, 190.0);
    let url = WebviewUrl::App(format!("index.html#guard={ai}").into());
    let Ok(win) = WebviewWindowBuilder::new(app, "guard", url)
        .title("Maskator")
        .inner_size(w, h)
        .resizable(false)
        .decorations(false)
        .always_on_top(true)
        .skip_taskbar(true)
        .focused(true)
        .visible(false)
        .build()
    else {
        return;
    };
    if let Ok(Some(m)) = win.primary_monitor() {
        let s = m.scale_factor();
        let size = m.size();
        let pos = m.position();
        let x = pos.x + size.width as i32 - ((w + 24.0) * s) as i32;
        let y = pos.y + size.height as i32 - ((h + 72.0) * s) as i32;
        let _ = win.set_position(PhysicalPosition::new(x, y));
    }
    let _ = win.show();
    let _ = win.set_focus();
}

pub fn show_main(app: &AppHandle) {
    if let Some(w) = app.get_webview_window("main") {
        let _ = w.show();
        let _ = w.unminimize();
        let _ = w.set_focus();
    }
}

#[cfg(test)]
mod tests {
    use super::ai_name;

    #[test]
    fn rozpoznaje_aplikacje_ai() {
        assert_eq!(ai_name("ChatGPT.exe"), Some("ChatGPT"));
        assert_eq!(ai_name("Claude.exe"), Some("Claude"));
        assert_eq!(ai_name("Claude"), Some("Claude"));
        assert_eq!(ai_name("claude"), None); // Claude Code w terminalu
        assert_eq!(ai_name("Claude Helper"), None);
        assert_eq!(ai_name("chrome.exe"), None);
    }
}
