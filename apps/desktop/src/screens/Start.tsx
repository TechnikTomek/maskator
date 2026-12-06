import { useContext, useState } from "react";
import { open } from "@tauri-apps/plugin-dialog";
import { useFileDrop } from "../useDrop";
import { errorText, I18nContext, useT } from "../i18n";

const EXT = ["docx", "docm", "pptx", "pptm", "xlsx", "xlsm", "csv", "txt", "md", "pdf"];

export default function Start({
  hasJob,
  onFiles,
  onRestoreFile,
  onNewJob,
}: {
  hasJob: boolean;
  onFiles: (paths: string[]) => Promise<{ path: string; message: string }[]>;
  onRestoreFile: (p: string) => void;
  onNewJob: () => void;
}) {
  const t = useT();
  const lang = useContext(I18nContext);
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<string[]>([]);

  const handle = async (paths: string[]) => {
    const key = paths.find((p) => p.toLowerCase().endsWith(".anonkey"));
    if (key) return onRestoreFile(key);
    setBusy(true);
    setErrors([]);
    try {
      const errs = await onFiles(paths);
      setErrors(errs.map((e) => `${e.path.split(/[\\/]/).pop()}: ${e.message}`));
    } catch (e) {
      setErrors([errorText(lang, e)]);
    } finally {
      setBusy(false);
    }
  };
  const over = useFileDrop(handle);

  const choose = async () => {
    const sel = await open({ multiple: true, filters: [{ name: "Dokumenty", extensions: EXT }] });
    if (sel) handle(Array.isArray(sel) ? sel : [sel]);
  };

  return (
    <div className="page">
      <h1>Maskator</h1>
      <p className="sub">{t("start.batch")}</p>
      {errors.map((e) => (
        <div key={e} className="alert err">
          {e}
        </div>
      ))}
      <div className={"drop" + (over ? " over" : "")}>
        <div className="drop-icon">📄</div>
        <h2>{t("start.title")}</h2>
        <p className="muted">{t("start.formats")}</p>
        <div className="row" style={{ justifyContent: "center", marginTop: 14 }}>
          <button className="btn primary" onClick={choose} disabled={busy}>
            {busy && <span className="spinner" />}
            {t("start.choose")}
          </button>
          {hasJob && (
            <button className="btn" onClick={onNewJob}>
              ✕ {lang === "pl" ? "Nowe zadanie" : "New job"}
            </button>
          )}
        </div>
      </div>
      <p className="muted small" style={{ marginTop: 14 }}>
        {t("start.restoreHint")}
      </p>
      {import.meta.env.DEV && !("__TAURI_INTERNALS__" in window) && (
        <form
          className="row"
          onSubmit={(e) => {
            e.preventDefault();
            const v = (e.currentTarget.elements.namedItem("paths") as HTMLInputElement).value;
            handle(v.split(";").map((x) => x.trim()).filter(Boolean));
          }}
        >
          <input name="paths" className="input grow mono" placeholder="DEV: ścieżki plików oddzielone ;" />
          <button className="btn">DEV</button>
        </form>
      )}
    </div>
  );
}
