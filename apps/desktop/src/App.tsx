import { useCallback, useEffect, useState } from "react";
import { listen } from "@tauri-apps/api/event";
import { call, guard, Meta, restartEngine, Settings, Snapshot, startupFiles } from "./rpc";
import { errorText, I18nContext, Key, Lang, dictionaries } from "./i18n";
import VaultGate from "./screens/VaultGate";
import Start from "./screens/Start";
import Editor from "./screens/Editor";
import ExportScreen from "./screens/Export";
import Restore from "./screens/Restore";
import History from "./screens/History";
import SettingsScreen from "./screens/Settings";

export type Screen = "start" | "editor" | "export" | "restore" | "history" | "settings";

const NAV: { id: Screen; key: Key; kbd: string }[] = [
  { id: "start", key: "nav.start", kbd: "Ctrl+1" },
  { id: "editor", key: "nav.editor", kbd: "Ctrl+2" },
  { id: "export", key: "nav.export", kbd: "Ctrl+3" },
  { id: "restore", key: "nav.restore", kbd: "Ctrl+4" },
  { id: "history", key: "nav.history", kbd: "Ctrl+5" },
  { id: "settings", key: "nav.settings", kbd: "Ctrl+6" },
];

export default function App() {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [fatal, setFatal] = useState<{ text: string; detail?: string } | null>(null);
  const [screen, setScreen] = useState<Screen>("start");
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [restorePath, setRestorePath] = useState<string | null>(null);
  const [anonkeyPath, setAnonkeyPath] = useState<string | null>(null);
  const [aiOpened, setAiOpened] = useState<string | null>(null);

  const lang: Lang = meta?.settings.language ?? "pl";
  const t = (k: Key) => dictionaries[lang][k];

  const reloadMeta = useCallback(async () => {
    try {
      setMeta(await call<Meta>("meta"));
      setFatal(null);
    } catch (e) {
      setFatal({ text: errorText("pl", e), detail: (e as { detail?: string }).detail });
    }
  }, []);

  useEffect(() => {
    reloadMeta();
  }, [reloadMeta]);

  // motyw
  useEffect(() => {
    const theme = meta?.settings.theme ?? "system";
    if (theme === "system") document.documentElement.removeAttribute("data-theme");
    else document.documentElement.setAttribute("data-theme", theme);
    document.documentElement.lang = lang;
  }, [meta?.settings.theme, lang]);

  // strażnik AI: włączony zgodnie z ustawieniem (także autostart w tle)
  const aiGuard = meta?.settings.ai_guard;
  useEffect(() => {
    if (aiGuard === undefined) return;
    guard.set(aiGuard).catch(() => undefined);
  }, [aiGuard]);

  // „Tak, anonimizuj” w okienku strażnika albo otwarcie AI, gdy Maskator jest na wierzchu
  useEffect(() => {
    const un = [
      listen("guard-open", () => {
        setScreen("start");
        setAiOpened(null);
      }),
      listen<string>("guard-ai", (e) => {
        setScreen("start");
        setAiOpened(e.payload);
      }),
    ];
    return () => un.forEach((p) => p.then((f) => f()).catch(() => undefined));
  }, []);

  // pliki z linii poleceń (dwuklik na .anonkey, „Otwórz za pomocą”)
  useEffect(() => {
    startupFiles()
      .then((files) => {
        const key = files.find((f) => f.toLowerCase().endsWith(".anonkey"));
        if (key) {
          setAnonkeyPath(key);
          setScreen("history");
        }
      })
      .catch(() => undefined);
  }, []);

  // skróty klawiszowe
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!(e.ctrlKey || e.metaKey)) return;
      const n = Number(e.key);
      if (n >= 1 && n <= NAV.length) {
        e.preventDefault();
        setScreen(NAV[n - 1].id);
      } else if (e.key.toLowerCase() === "e" && snap?.job_id) {
        e.preventDefault();
        setScreen("export");
      } else if (e.key.toLowerCase() === "r") {
        e.preventDefault();
        setScreen("restore");
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [snap?.job_id]);

  const updateSettings = async (patch: Partial<Settings>) => {
    const s = await call<Settings>("settings.update", { patch });
    setMeta((m) => (m ? { ...m, settings: s } : m));
  };

  if (fatal) {
    return (
      <div className="gate">
        <div className="card">
          <h2>Maskator</h2>
          <div className="alert err">{fatal.text}</div>
          {fatal.detail && (
            <details open>
              <summary className="muted small">Szczegóły (do zgłoszenia błędu)</summary>
              <pre className="out small" style={{ userSelect: "text" }}>
                {fatal.detail}
              </pre>
            </details>
          )}
          <button
            className="btn"
            onClick={async () => {
              setFatal(null);
              await restartEngine().catch(() => undefined);
              reloadMeta();
            }}
          >
            Spróbuj ponownie
          </button>
        </div>
      </div>
    );
  }
  if (!meta) {
    return (
      <div className="gate">
        <span className="spinner" />
      </div>
    );
  }

  return (
    <I18nContext.Provider value={lang}>
      {!meta.vault.unlocked ? (
        <VaultGate vault={meta.vault} onUnlocked={reloadMeta} aiGuard={meta.settings.ai_guard ?? true} />
      ) : (
        <div className="app">
          <nav className="nav">
            <div className="brand">
              <div className="brand-mark">
                <i />
              </div>
              Maskator
            </div>
            {NAV.map((n) => (
              <button
                key={n.id}
                className={screen === n.id ? "active" : ""}
                onClick={() => setScreen(n.id)}
                disabled={(n.id === "editor" || n.id === "export") && !snap?.job_id}
              >
                {t(n.key)}
                <kbd>{n.kbd}</kbd>
              </button>
            ))}
            <div className="nav-foot">
              <span className="dot" />
              <span>{t("nav.offline")}</span>
            </div>
          </nav>
          <main className="main">
            {aiOpened && (
              <div className="alert ok guard-banner">
                <span>{t("guard.banner").replace("{ai}", aiOpened)}</span>
                <button className="btn sm ghost" onClick={() => setAiOpened(null)}>
                  ×
                </button>
              </div>
            )}
            {screen === "start" && (
              <Start
                hasJob={!!snap?.job_id}
                onFiles={async (paths) => {
                  const res = snap?.job_id
                    ? await call<Snapshot>("job.add_files", { job_id: snap.job_id, paths })
                    : await call<Snapshot>("job.create", { paths });
                  setSnap({ ...res, job_id: res.job_id ?? snap?.job_id });
                  if (res.docs && res.docs.length) setScreen("editor");
                  return res.errors ?? [];
                }}
                onRestoreFile={(p) => {
                  setRestorePath(p);
                  setScreen("restore");
                }}
                onNewJob={async () => {
                  if (snap?.job_id) await call("job.close", { job_id: snap.job_id });
                  setSnap(null);
                }}
              />
            )}
            {screen === "editor" && snap?.job_id && (
              <Editor
                meta={meta}
                snap={snap}
                setSnap={(s) => setSnap((old) => ({ ...old, ...s, job_id: old?.job_id }))}
                goExport={() => setScreen("export")}
                goStart={() => setScreen("start")}
              />
            )}
            {screen === "export" && snap?.job_id && <ExportScreen meta={meta} snap={snap} />}
            {screen === "restore" && (
              <Restore initialPath={restorePath} clearInitial={() => setRestorePath(null)} />
            )}
            {screen === "history" && (
              <History initialImport={anonkeyPath} clearInitial={() => setAnonkeyPath(null)} />
            )}
            {screen === "settings" && (
              <SettingsScreen meta={meta} update={updateSettings} onLocked={reloadMeta} />
            )}
          </main>
        </div>
      )}
    </I18nContext.Provider>
  );
}
