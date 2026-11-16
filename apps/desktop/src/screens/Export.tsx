import { useContext, useState } from "react";
import { ask, open } from "@tauri-apps/plugin-dialog";
import { call, ExportResult, Meta, Snapshot } from "../rpc";
import { errorText, I18nContext, useT } from "../i18n";

function dirOf(p: string) {
  const i = Math.max(p.lastIndexOf("\\"), p.lastIndexOf("/"));
  return i > 0 ? p.slice(0, i) : p;
}

export default function ExportScreen({ meta, snap }: { meta: Meta; snap: Snapshot }) {
  const t = useT();
  const lang = useContext(I18nContext);
  const firstPath = snap.docs?.[0]?.path ?? "";
  const [folder, setFolder] = useState(firstPath ? dirOf(firstPath) : "");
  const [visible, setVisible] = useState(meta.settings.visible_id);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [res, setRes] = useState<ExportResult | null>(null);
  const [copied, setCopied] = useState(false);

  const active = snap.entities.filter((e) => e.enabled);
  const redactions = active.filter((e) => e.mode === "redact");

  const choose = async () => {
    const d = await open({ directory: true, defaultPath: folder || undefined });
    if (typeof d === "string") setFolder(d);
  };

  const run = async () => {
    if (redactions.length) {
      const ok = await ask(t("export.redactWarn"), { title: "Maskator", kind: "warning" });
      if (!ok) return;
    }
    setBusy(true);
    setErr(null);
    try {
      setRes(await call<ExportResult>("job.export", { job_id: snap.job_id, out_dir: folder, visible_id: visible }));
    } catch (e) {
      setErr(errorText(lang, e));
    } finally {
      setBusy(false);
    }
  };

  const copy = async () => {
    if (!res) return;
    await navigator.clipboard.writeText(res.instruction);
    setCopied(true);
    setTimeout(() => setCopied(false), 1600);
  };

  return (
    <div className="page">
      <h1>{t("export.title")}</h1>
      <p className="sub">
        {snap.docs?.map((d) => d.name).join(", ")} · {active.length} {t("export.summary").split(",")[0]}
      </p>
      {err && <div className="alert err">{err}</div>}
      <div className="card">
        <label className="field">
          <span>{t("export.folder")}</span>
          <div className="row">
            <input className="input grow" value={folder} onChange={(e) => setFolder(e.target.value)} />
            <button className="btn" onClick={choose}>
              {t("export.chooseFolder")}
            </button>
          </div>
        </label>
        <label className="check">
          <input type="checkbox" checked={visible} onChange={(e) => setVisible(e.target.checked)} />
          <span>{t("export.visibleId")}</span>
        </label>
        {redactions.length > 0 && <div className="alert warn">⚠ {t("mode.redact.hint")} ({redactions.length})</div>}
        <button className="btn primary" disabled={busy || !folder} onClick={run}>
          {busy && <span className="spinner" />}
          {t("export.run")}
        </button>
      </div>

      {res && (
        <div className="card">
          <h2>
            {t("export.done")} <code>{res.session_id}</code>
          </h2>
          {res.warnings.length ? (
            res.warnings.map((w) => (
              <div key={w.file} className="alert err">
                {t("export.leaks")}: {w.file} ({w.parts.join(", ")})
              </div>
            ))
          ) : (
            <div className="alert ok">✓ {t("export.noLeaks")}</div>
          )}
          <h3>{t("common.files")}</h3>
          <ul className="mono">
            {res.files.map((f) => (
              <li key={f}>{f}</li>
            ))}
          </ul>
          <p className="muted small">
            {res.stats.entities} / {res.stats.occurrences} — {t("export.summary")}
          </p>
          <div className="row" style={{ marginTop: 10 }}>
            <h3 className="grow" style={{ margin: 0 }}>
              {t("export.instruction")}
            </h3>
            <button className="btn sm" onClick={copy}>
              {copied ? "✓ " + t("export.copied") : t("export.copy")}
            </button>
          </div>
          <pre className="out" style={{ marginTop: 8 }}>
            {res.instruction}
          </pre>
        </div>
      )}
    </div>
  );
}
