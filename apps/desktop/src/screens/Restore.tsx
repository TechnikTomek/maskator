import { useContext, useEffect, useMemo, useState } from "react";
import { open, save } from "@tauri-apps/plugin-dialog";
import { call, RestoreReport } from "../rpc";
import { errorText, I18nContext, Key, useT } from "../i18n";
import { useFileDrop } from "../useDrop";

type Override = { replacement?: string; skip?: boolean };

function Ctx({ text }: { text: string }) {
  const m = /^(.*)⟦(.*)⟧(.*)$/s.exec(text);
  if (!m) return <span className="ctx">{text}</span>;
  return (
    <span className="ctx">
      …{m[1]}
      <mark>{m[2]}</mark>
      {m[3]}…
    </span>
  );
}

function stamp(ts: number, lang: string) {
  return new Date(ts * 1000).toLocaleString(lang === "pl" ? "pl-PL" : "en-GB");
}

export default function Restore({ initialPath, clearInitial }: { initialPath: string | null; clearInitial: () => void }) {
  const t = useT();
  const lang = useContext(I18nContext);
  const [text, setText] = useState("");
  const [path, setPath] = useState<string | null>(null);
  const [rep, setRep] = useState<RestoreReport | null>(null);
  const [ov, setOv] = useState<Record<string, Override>>({});
  const [onlyUnsure, setOnlyUnsure] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [result, setResult] = useState<{ text?: string; file?: string } | null>(null);

  const analyze = async (p: string | null, txt?: string) => {
    setBusy(true);
    setErr(null);
    setResult(null);
    setOv({});
    try {
      setRep(await call<RestoreReport>("restore.analyze", p ? { path: p } : { text: txt }));
      setPath(p);
    } catch (e) {
      setErr(errorText(lang, e));
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    if (initialPath && !initialPath.toLowerCase().endsWith(".anonkey")) {
      analyze(initialPath);
      clearInitial();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialPath]);

  const over = useFileDrop((paths) => analyze(paths[0]));

  const choose = async () => {
    const f = await open({ multiple: false, filters: [{ name: "AI", extensions: ["xlsx", "xlsm", "csv", "txt", "md", "docx", "pptx", "pdf"] }] });
    if (typeof f === "string") analyze(f);
  };

  const chooseSession = async (sid: string) => {
    if (!rep) return;
    setBusy(true);
    try {
      setRep(await call<RestoreReport>("restore.choose", { job_id: rep.job_id, session_id: sid }));
      setOv({});
    } catch (e) {
      setErr(errorText(lang, e));
    } finally {
      setBusy(false);
    }
  };

  const commit = async () => {
    if (!rep) return;
    setErr(null);
    try {
      let out_path: string | undefined;
      if (path) {
        const ext = path.split(".").pop();
        const def = path.replace(/(\.[^.\\/]+)$/, "_przywrocony$1");
        const chosen = await save({ defaultPath: def, filters: [{ name: ext ?? "", extensions: [ext ?? "*"] }] });
        if (!chosen) return;
        out_path = chosen;
      }
      setResult(await call("restore.commit", { job_id: rep.job_id, overrides: ov, out_path }));
    } catch (e) {
      setErr(errorText(lang, e));
    }
  };

  const matches = useMemo(() => (rep?.matches ?? []).filter((m) => !onlyUnsure || !m.sure), [rep, onlyUnsure]);

  return (
    <div className="page">
      <h1>{t("restore.title")}</h1>
      <p className="sub">{t("restore.drop")}</p>
      {err && <div className="alert err">{err}</div>}

      <div className={"card drop" + (over ? " over" : "")} style={{ padding: 18, textAlign: "left" }}>
        <div className="row" style={{ marginBottom: 10 }}>
          <button className="btn" onClick={choose} disabled={busy}>
            📄 {t("restore.chooseFile")}
          </button>
          {path && <span className="mono small muted">{path}</span>}
        </div>
        <textarea className="input paste" placeholder={t("restore.paste")} value={text} onChange={(e) => setText(e.target.value)} />
        <div className="row" style={{ marginTop: 10 }}>
          <button className="btn primary" disabled={busy || !text.trim()} onClick={() => analyze(null, text)}>
            {busy && <span className="spinner" />}
            {t("restore.analyze")}
          </button>
        </div>
      </div>

      {rep && (
        <div className="card">
          <div className="row" style={{ marginBottom: 12 }}>
            <h2 className="grow" style={{ margin: 0 }}>
              {t("restore.session")}: {rep.session_id ? <code>{rep.session_id}</code> : "—"}
            </h2>
            {rep.candidates.length > 0 && (
              <select className="input" style={{ width: "auto" }} value={rep.session_id ?? ""} onChange={(e) => chooseSession(e.target.value)}>
                {rep.candidates.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.id} · {c.reasons.map((r) => t(`restore.reason.${r}` as Key)).join(", ")}
                    {c.summary ? ` · ${c.summary.files.join(", ")}` : ""}
                  </option>
                ))}
              </select>
            )}
          </div>

          {!rep.session_id && (
            <>
              <p>{t("restore.noSession")}</p>
              <table className="list">
                <tbody>
                  {(rep.recent ?? []).map((s) => (
                    <tr key={s.id}>
                      <td>
                        <code>{s.id}</code>
                      </td>
                      <td>{stamp(s.created, lang)}</td>
                      <td>{s.files.join(", ")}</td>
                      <td>
                        <button className="btn sm" onClick={() => chooseSession(s.id)}>
                          ✓
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          )}

          {rep.session_id && (
            <>
              <div className="stats">
                <div className="stat">
                  <b>{rep.stats.replacements}</b>
                  {t("restore.replacements")}
                </div>
                <div className={"stat" + (rep.stats.uncertain ? " warn" : "")}>
                  <b>{rep.stats.uncertain}</b>
                  {t("restore.uncertain")}
                </div>
                <div className={"stat" + (rep.stats.unknown ? " err" : "")}>
                  <b>{rep.stats.unknown}</b>
                  {t("restore.unknown")}
                </div>
                <div className="stat">
                  <b>{rep.stats.missing}</b>
                  {t("restore.missing")}
                </div>
              </div>

              <label className="check">
                <input type="checkbox" checked={onlyUnsure} onChange={(e) => setOnlyUnsure(e.target.checked)} />
                <span>{t("restore.onlyUncertain")}</span>
              </label>
              <div style={{ maxHeight: 420, overflow: "auto" }}>
                <table className="list">
                  <thead>
                    <tr>
                      <th>{lang === "pl" ? "Miejsce" : "Location"}</th>
                      <th>{lang === "pl" ? "Kontekst" : "Context"}</th>
                      <th style={{ width: 260 }}>{lang === "pl" ? "Zamień na" : "Replace with"}</th>
                      <th>{t("restore.skip")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {matches.map((m) => (
                      <tr key={m.id} className={m.sure ? "" : "unsure"}>
                        <td className="small muted">
                          {m.loc}
                          <br />
                          <span className={"badge" + (m.sure ? "" : " warn")}>{m.kind}</span>
                        </td>
                        <td>
                          <Ctx text={m.context} />
                          {m.note && <div className="small" style={{ color: "var(--warn)" }}>{m.note}</div>}
                        </td>
                        <td>
                          <input
                            className="input"
                            value={ov[m.id]?.replacement ?? m.replacement}
                            onChange={(e) => setOv((o) => ({ ...o, [m.id]: { ...o[m.id], replacement: e.target.value } }))}
                          />
                        </td>
                        <td>
                          <input
                            type="checkbox"
                            checked={!!ov[m.id]?.skip}
                            onChange={(e) => setOv((o) => ({ ...o, [m.id]: { ...o[m.id], skip: e.target.checked } }))}
                          />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {rep.unknown_tokens.length > 0 && (
                <>
                  <h3 style={{ marginTop: 16 }}>{t("restore.unknownTitle")}</h3>
                  {rep.unknown_tokens.map((u, i) => (
                    <div key={i} className="small">
                      <code>{u.found}</code> — <Ctx text={u.context} />
                    </div>
                  ))}
                </>
              )}
              {rep.missing.length > 0 && (
                <details style={{ marginTop: 16 }}>
                  <summary className="muted">
                    {t("restore.missingTitle")} ({rep.missing.length})
                  </summary>
                  {rep.missing.map((m) => (
                    <div key={m.entry} className="small">
                      <code>{m.replacement}</code> → {m.original}
                    </div>
                  ))}
                </details>
              )}

              <div className="row" style={{ marginTop: 16 }}>
                <button className="btn primary" onClick={commit}>
                  {rep.is_text ? t("restore.apply") : t("restore.save")}
                </button>
              </div>
              {result?.file && (
                <div className="alert ok" style={{ marginTop: 12 }}>
                  ✓ {t("restore.saved")} <span className="mono">{result.file}</span>
                </div>
              )}
              {result?.text !== undefined && (
                <div style={{ marginTop: 12 }}>
                  <div className="row">
                    <h3 className="grow">{t("restore.result")}</h3>
                    <button className="btn sm" onClick={() => navigator.clipboard.writeText(result.text ?? "")}>
                      {t("export.copy")}
                    </button>
                  </div>
                  <pre className="out">{result.text}</pre>
                </div>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}
