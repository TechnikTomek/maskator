//! Uruchamianie silnika (Python sidecar) i komunikacja JSON-RPC przez stdin/stdout.
//! Silnik nie otwiera żadnych portów – cała komunikacja odbywa się przez potoki procesu.

use serde_json::{json, Value};
use std::collections::HashMap;
use std::io::{BufRead, BufReader, Write};
use std::path::PathBuf;
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, Mutex};
use tauri::{AppHandle, Manager};
use tokio::sync::oneshot;

type Pending = Arc<Mutex<HashMap<u64, oneshot::Sender<Value>>>>;

pub struct Engine {
    log_path: PathBuf,
    stdin: Mutex<ChildStdin>,
    child: Mutex<Child>,
    pending: Pending,
    next_id: AtomicU64,
}

fn engine_command(app: &AppHandle) -> Result<Command, String> {
    // 1) jawnie wskazany silnik (np. do testów)
    if let Ok(path) = std::env::var("MASKATOR_ENGINE") {
        return Ok(Command::new(path));
    }
    // 2) wersja deweloperska: Python z engine/.venv
    if cfg!(debug_assertions) {
        let repo = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../../engine");
        let py = if cfg!(windows) {
            repo.join(".venv/Scripts/python.exe")
        } else {
            repo.join(".venv/bin/python")
        };
        if py.exists() {
            let mut cmd = Command::new(py);
            cmd.arg("-m").arg("maskator_engine").current_dir(&repo);
            return Ok(cmd);
        }
    }
    // 3) wersja zainstalowana: zasoby aplikacji
    let res = app.path().resource_dir().map_err(|e| e.to_string())?;
    let exe = if cfg!(windows) {
        res.join("engine").join("maskator-engine.exe")
    } else {
        res.join("engine").join("maskator-engine")
    };
    if !exe.exists() {
        return Err(format!("Nie znaleziono silnika: {}", exe.display()));
    }
    Ok(Command::new(exe))
}

impl Engine {
    pub fn spawn(app: &AppHandle) -> Result<Engine, String> {
        let data_dir = app.path().app_data_dir().map_err(|e| e.to_string())?;
        std::fs::create_dir_all(&data_dir).map_err(|e| e.to_string())?;
        let mut cmd = engine_command(app)?;
        // stderr silnika do pliku: w aplikacji okienkowej Windows nie ma konsoli, a log ułatwia diagnozę
        let log_path = data_dir.join("engine.log");
        let stderr = match std::fs::File::create(&log_path) {
            Ok(f) => Stdio::from(f),
            Err(_) => Stdio::null(),
        };
        cmd.arg("--data-dir")
            .arg(&data_dir)
            .env("PYTHONIOENCODING", "utf-8")
            .env("PYTHONUTF8", "1")
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(stderr);
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            const CREATE_NO_WINDOW: u32 = 0x0800_0000;
            cmd.creation_flags(CREATE_NO_WINDOW);
        }
        let mut child = cmd.spawn().map_err(|e| format!("Nie udało się uruchomić silnika: {e}"))?;
        let stdout = child.stdout.take().ok_or("brak stdout")?;
        let stdin = child.stdin.take().ok_or("brak stdin")?;
        let pending: Pending = Arc::new(Mutex::new(HashMap::new()));
        let reader_pending = pending.clone();
        std::thread::spawn(move || {
            let mut reader = BufReader::new(stdout);
            let mut buf = Vec::new();
            loop {
                buf.clear();
                match reader.read_until(b'\n', &mut buf) {
                    Ok(0) | Err(_) => break,
                    Ok(_) => {}
                }
                // tolerancyjnie: pojedynczy zły bajt nie może zerwać komunikacji
                let line = String::from_utf8_lossy(&buf);
                let Ok(msg) = serde_json::from_str::<Value>(line.trim()) else { continue };
                if let Some(id) = msg.get("id").and_then(Value::as_u64) {
                    if let Some(tx) = reader_pending.lock().unwrap().remove(&id) {
                        let _ = tx.send(msg);
                    }
                }
            }
            // proces silnika zakończył się – zrywamy oczekujące wywołania
            reader_pending.lock().unwrap().clear();
        });
        Ok(Engine {
            log_path,
            stdin: Mutex::new(stdin),
            child: Mutex::new(child),
            pending,
            next_id: AtomicU64::new(1),
        })
    }

    pub async fn call(&self, method: &str, params: Value) -> Result<Value, Value> {
        let id = self.next_id.fetch_add(1, Ordering::SeqCst);
        let (tx, rx) = oneshot::channel();
        self.pending.lock().unwrap().insert(id, tx);
        let line = json!({"id": id, "method": method, "params": params}).to_string();
        {
            let mut stdin = self.stdin.lock().unwrap();
            if writeln!(stdin, "{line}").and_then(|_| stdin.flush()).is_err() {
                self.pending.lock().unwrap().remove(&id);
                return Err(self.crash_error());
            }
        }
        match rx.await {
            Ok(msg) => {
                if let Some(err) = msg.get("error") {
                    Err(err.clone())
                } else {
                    Ok(msg.get("result").cloned().unwrap_or(Value::Null))
                }
            }
            Err(_) => Err(self.crash_error()),
        }
    }

    /// Błąd z końcówką logu silnika – żeby było wiadomo, CO poszło nie tak.
    fn crash_error(&self) -> Value {
        let tail = std::fs::read_to_string(&self.log_path)
            .map(|t| {
                let lines: Vec<&str> = t.lines().collect();
                lines[lines.len().saturating_sub(12)..].join("\n")
            })
            .unwrap_or_default();
        let exit = self
            .child
            .lock()
            .ok()
            .and_then(|mut c| c.try_wait().ok().flatten())
            .map(|s| s.to_string())
            .unwrap_or_else(|| "działa, ale nie odpowiada".into());
        json!({
            "code": "engine_crashed",
            "message": "Silnik zakończył działanie",
            "detail": format!("Proces: {exit}\nLog: {}\n{tail}", self.log_path.display())
        })
    }

    pub fn kill(&self) {
        let _ = self.child.lock().unwrap().kill();
    }
}
