import { useCallback, useContext, useEffect, useState } from "react";
import { ask, open, save } from "@tauri-apps/plugin-dialog";
import { call, SessionSummary } from "../rpc";
import { errorText, I18nContext, useT } from "../i18n";

export default function History({ initialImport, clearInitial }: { initialImport: string | null; clearInitial: () => void }) {
  const t = useT();
  const lang = useContext(I18nContext);
  const [list, setList] = useState<SessionSummary[]>([]);
  const [sel, setSel] = useState<Set<string>>(new Set());
  const [msg, setMsg] = useState<{ kind: "ok" | "err"; text: string } | null>(null);
  const [pwFor, setPwFor] = useState<null | { action: "export" | "import"; path: string }>(null);
  const [pw, setPw] = useState("");

  const load = useCallback(async () => {
    try {
      setList(await call<SessionSummary[]>("sessions.list"));
    } catch (e) {
      setMsg({ kind: "err", text: errorText(lang, e) });
    }
  }, [lang]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (initialImport) {
      setPwFor({ action: "import", path: initialImport });
      clearInitial();
    }
  }, [initialImport, clearInitial]);

  const toggle = (id: string) =>
    setSel((s) => {
      const n = new Set(s);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });

  const del = async () => {
    if (!(await ask(t("history.deleteConfirm"), { title: "Maskator", kind: "warning" }))) return;
    await call("sessions.delete", { ids: [...sel] });
    setSel(new Set());
    load();
  };

  const startExport = async () => {
    const p = await save({ defaultPath: `maskator-${new Date().toISOString().slice(0, 10)}.anonkey`, filters: [{ name: "Maskator", extensions: ["anonkey"] }] });
    if (p) setPwFor({ action: "export", path: p });
  };

  const startImport = async () => {
    const p = await open({ multiple: false, filters: [{ name: "Maskator", extensions: ["anonkey"] }] });
    if (typeof p === "string") setPwFor({ action: "import", path: p });
  };

  const finish = async () => {
    if (!pwFor) return;
    try {
      if (pwFor.action === "export") {
        const r = await call<{ file: string; count: number }>("sessions.export", { ids: [...sel], password: pw, path: pwFor.path });
        setMsg({ kind: "ok", text: `✓ ${r.file} (${r.count})` });
      } else {
        const r = await call<{ imported: string[] }>("sessions.import", { path: pwFor.path, password: pw });
        setMsg({ kind: "ok", text: `${t("history.imported")} ${r.imported.join(", ")}` });
        load();
      }
      setPwFor(null);
      setPw("");
    } catch (e) {
      setMsg({ kind: "err", text: errorText(lang, e) });
    }
  };

  return (
    <div className="page">
      <h1>{t("history.title")}</h1>
      <p className="sub">{list.length} · AES-256-GCM</p>
      {msg && <div className={"alert " + msg.kind}>{msg.text}</div>}
      <div className="row" style={{ marginBottom: 12 }}>
        <button className="btn" disabled={!sel.size} onClick={startExport}>
          ⇩ {t("history.export")}
        </button>
        <button className="btn" onClick={startImport}>
          ⇧ {t("history.import")}
        </button>
        <span className="grow" />
        <button className="btn danger" disabled={!sel.size} onClick={del}>
          {t("history.delete")}
        </button>
      </div>
      {pwFor && (
        <div className="card">
          <label className="field">
            <span>
              {t("history.filePassword")} — <span className="mono small">{pwFor.path}</span>
            </span>
            <input className="input" type="password" autoFocus value={pw} onChange={(e) => setPw(e.target.value)} onKeyDown={(e) => e.key === "Enter" && finish()} />
          </label>
          <div className="row">
            <button className="btn primary" disabled={pw.length < 8} onClick={finish}>
              {t("common.ok")}
            </button>
            <button className="btn" onClick={() => setPwFor(null)}>
              {t("common.cancel")}
            </button>
          </div>
        </div>
      )}
      <div className="card" style={{ padding: 0 }}>
        {list.length === 0 ? (
          <p className="muted" style={{ padding: 18 }}>
            {t("history.empty")}
          </p>
        ) : (
          <table className="list">
            <thead>
              <tr>
                <th style={{ width: 30 }}>
                  <input type="checkbox" checked={sel.size === list.length} onChange={(e) => setSel(new Set(e.target.checked ? list.map((s) => s.id) : []))} />
                </th>
                <th>ID</th>
                <th>{lang === "pl" ? "Data" : "Date"}</th>
                <th>{t("common.files")}</th>
                <th>{lang === "pl" ? "Dane" : "Data"}</th>
              </tr>
            </thead>
            <tbody>
              {list.map((s) => (
                <tr key={s.id} onClick={() => toggle(s.id)} style={{ cursor: "pointer" }}>
                  <td>
                    <input type="checkbox" checked={sel.has(s.id)} readOnly />
                  </td>
                  <td>
                    <code>{s.id}</code>
                  </td>
                  <td>{new Date(s.created * 1000).toLocaleString(lang === "pl" ? "pl-PL" : "en-GB")}</td>
                  <td>{s.files.join(", ")}</td>
                  <td className="small muted">
                    {Object.entries(s.counts)
                      .map(([k, v]) => `${k} ${v}`)
                      .join(" · ")}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
