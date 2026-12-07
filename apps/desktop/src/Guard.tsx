import { useEffect, useState } from "react";
import { call, guard, Meta } from "./rpc";
import { dictionaries, Key, Lang } from "./i18n";

/** Małe okienko w rogu ekranu: „Otwierasz ChatGPT – nie chcesz zanonimizować plików?” */
export default function Guard({ ai }: { ai: string }) {
  const [lang, setLang] = useState<Lang>("pl");
  const t = (k: Key) => dictionaries[lang][k].replace("{ai}", ai);

  useEffect(() => {
    document.documentElement.classList.add("guard-root");
    call<Meta>("meta")
      .then((m) => {
        setLang(m.settings.language);
        const theme = m.settings.theme;
        if (theme !== "system") document.documentElement.setAttribute("data-theme", theme);
      })
      .catch(() => undefined);
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && guard.close();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const never = async () => {
    await call("settings.update", { patch: { ai_guard: false } }).catch(() => undefined);
    await guard.set(false).catch(() => undefined);
    guard.close();
  };

  return (
    <div className="guard" data-tauri-drag-region>
      <div className="guard-head" data-tauri-drag-region>
        <div className="brand-mark">
          <i />
        </div>
        <b data-tauri-drag-region>{t("guard.title")}</b>
        <button className="guard-x" onClick={() => guard.close()} aria-label="×">
          ×
        </button>
      </div>
      <p data-tauri-drag-region>{t("guard.text")}</p>
      <div className="guard-actions">
        <button className="btn primary" autoFocus onClick={() => guard.openMain()}>
          {t("guard.yes")}
        </button>
        <button className="btn" onClick={() => guard.close()}>
          {t("guard.no")}
        </button>
        <button className="btn sm ghost" onClick={never}>
          {t("guard.never")}
        </button>
      </div>
    </div>
  );
}
