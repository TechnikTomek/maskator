import { useContext, useState } from "react";
import { save } from "@tauri-apps/plugin-dialog";
import { call } from "../rpc";
import { errorText, I18nContext, useT } from "../i18n";

interface ExportAllResult {
  file: string;
  count: number;
  verified: boolean;
  size: number;
  preview: { header: { format: string; version: number; kdf: Record<string, unknown> }; data_sample: string; data_len: number };
  history: { id: string; created?: number; files: string[]; counts: Record<string, number> }[];
}

/** Siła hasła: 0–4 (długość + rodzaje znaków). */
function strength(pw: string): number {
  let s = 0;
  if (pw.length >= 12) s++;
  if (pw.length >= 16) s++;
  if (/[a-ząćęłńóśźż]/.test(pw) && /[A-ZĄĆĘŁŃÓŚŹŻ]/.test(pw)) s++;
  if (/\d/.test(pw) && /[^\p{L}\d]/u.test(pw)) s++;
  return s;
}

export default function BackupAll() {
  const t = useT();
  const lang = useContext(I18nContext);
  const [pw, setPw] = useState("");
  const [pw2, setPw2] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [res, setRes] = useState<ExportAllResult | null>(null);

  const st = strength(pw);
  const okPw = pw.length >= 12 && /\p{L}/u.test(pw) && /[^\p{L}]/u.test(pw);
  const canGo = okPw && pw === pw2 && !busy;

  const run = async () => {
    setErr(null);
    const path = await save({
      defaultPath: `maskator-historia-${new Date().toISOString().slice(0, 10)}.anonkey`,
      filters: [{ name: "Maskator", extensions: ["anonkey"] }],
    });
    if (!path) return;
    setBusy(true);
    try {
      setRes(await call<ExportAllResult>("sessions.export_all", { password: pw, password2: pw2, path }));
      setPw("");
      setPw2("");
    } catch (e) {
      setErr(errorText(lang, e));
    } finally {
      setBusy(false);
    }
  };

  const fmtDate = (s?: number) => (s ? new Date(s * 1000).toLocaleString(lang === "pl" ? "pl-PL" : "en-GB") : "–");

  return (
    <div className="card">
      <h2>{t("backup.title")}</h2>
      <p className="muted small">{t("backup.desc")}</p>
      <ul className="backup-points small">
        <li>{t("backup.p1")}</li>
        <li>{t("backup.p2")}</li>
        <li>{t("backup.p3")}</li>
        <li>{t("backup.p4")}</li>
      </ul>
      {err && <div className="alert err">{err}</div>}
      <div className="row">
        <input className="input grow" type="password" autoComplete="new-password" placeholder={t("backup.pw")} value={pw} onChange={(e) => setPw(e.target.value)} />
        <input
          className="input grow"
          type="password"
          autoComplete="new-password"
          placeholder={t("backup.pw2")}
          value={pw2}
          onChange={(e) => setPw2(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && canGo && run()}
        />
        <button className="btn primary" disabled={!canGo} onClick={run}>
          {busy && <span className="spinner" />}
          {t("backup.go")}
        </button>
      </div>
      {pw && (
        <div className="pw-meter" aria-label={t("backup.strength")}>
          <div className={"bar s" + st} style={{ width: `${(Math.max(st, 1) / 4) * 100}%` }} />
          <span className="small muted">
            {!okPw ? t("backup.weak") : pw2 && pw !== pw2 ? t("backup.mismatch") : [t("backup.s1"), t("backup.s1"), t("backup.s2"), t("backup.s3"), t("backup.s4")][st]}
          </span>
        </div>
      )}

      {res && (
        <div className="backup-result">
          <div className="alert ok">
            ✓ {t("backup.done").replace("{n}", String(res.count))} {res.verified && t("backup.verified")}
            <div className="small mono" style={{ marginTop: 4, wordBreak: "break-all" }}>
              {res.file} · {(res.size / 1024).toFixed(1)} KB
            </div>
          </div>
          <div className="backup-compare">
            <div>
              <h3>{t("backup.inside")}</h3>
              <p className="small muted">{t("backup.insideHint")}</p>
              <pre className="cipher">
                {`{
  "format": "${res.preview.header.format}",
  "version": ${res.preview.header.version},
  "kdf": ${JSON.stringify(res.preview.header.kdf)},
  "data": "${res.preview.data_sample}…"
}`}
              </pre>
              <p className="small muted">{t("backup.insideLen").replace("{n}", res.preview.data_len.toLocaleString())}</p>
            </div>
            <div>
              <h3>{t("backup.youSee")}</h3>
              <p className="small muted">{t("backup.youSeeHint")}</p>
              <table className="list small">
                <thead>
                  <tr>
                    <th>{t("backup.colId")}</th>
                    <th>{t("backup.colDate")}</th>
                    <th>{t("backup.colFiles")}</th>
                    <th>{t("backup.colData")}</th>
                  </tr>
                </thead>
                <tbody>
                  {res.history.map((h) => (
                    <tr key={h.id}>
                      <td className="mono">{h.id}</td>
                      <td>{fmtDate(h.created)}</td>
                      <td>{h.files.join(", ")}</td>
                      <td>{Object.values(h.counts).reduce((a, b) => a + b, 0)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
