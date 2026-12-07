import { useContext, useEffect, useState } from "react";
import { call, keychain, Meta, Mode, Settings } from "../rpc";
import { errorText, I18nContext, useT } from "../i18n";
import BackupAll from "./BackupAll";

export default function SettingsScreen({ meta, update, onLocked }: { meta: Meta; update: (p: Partial<Settings>) => Promise<void>; onLocked: () => void }) {
  const t = useT();
  const lang = useContext(I18nContext);
  const s = meta.settings;
  const [terms, setTerms] = useState(s.custom_terms.map((x) => x[0]).join("\n"));
  const [regex, setRegex] = useState(s.custom_regex.map((x) => x[0]).join("\n"));
  const [oldPw, setOldPw] = useState("");
  const [newPw, setNewPw] = useState("");
  const [remember, setRemember] = useState<boolean | null>(null);
  const [msg, setMsg] = useState<{ kind: "ok" | "err"; text: string } | null>(null);

  useEffect(() => {
    keychain.get().then((k) => setRemember(!!k)).catch(() => setRemember(false));
  }, []);

  const saveRules = async () => {
    const lines = (v: string) => v.split("\n").map((x) => x.trim()).filter(Boolean);
    try {
      for (const rx of lines(regex)) new RegExp(rx);
    } catch (e) {
      return setMsg({ kind: "err", text: String(e) });
    }
    await update({
      custom_terms: lines(terms).map((x) => [x, "WLASNE"]),
      custom_regex: lines(regex).map((x) => [x, "WLASNE"]),
    });
    setMsg({ kind: "ok", text: t("settings.saved") });
  };

  const changePw = async () => {
    try {
      await call("vault.change_password", { old: oldPw, new: newPw });
      setOldPw("");
      setNewPw("");
      setMsg({ kind: "ok", text: t("settings.saved") });
    } catch (e) {
      setMsg({ kind: "err", text: errorText(lang, e) });
    }
  };

  const toggleRemember = async (on: boolean) => {
    try {
      if (on) {
        const pw = window.prompt(t("vault.password")) ?? "";
        if (!pw) return;
        const r = await call<{ key: string }>("vault.unlock", { password: pw });
        await keychain.set(r.key);
      } else {
        await keychain.remove();
      }
      setRemember(on);
    } catch (e) {
      setMsg({ kind: "err", text: errorText(lang, e) });
    }
  };

  return (
    <div className="page">
      <h1>{t("settings.title")}</h1>
      <p className="sub">Maskator {meta.version} · AGPL-3.0</p>
      {msg && <div className={"alert " + msg.kind}>{msg.text}</div>}

      <div className="card">
        <div className="row" style={{ alignItems: "flex-end" }}>
          <label className="field grow">
            <span>{t("settings.language")}</span>
            <select className="input" value={s.language} onChange={(e) => update({ language: e.target.value as Settings["language"] })}>
              <option value="pl">Polski</option>
              <option value="en">English</option>
            </select>
          </label>
          <label className="field grow">
            <span>{t("settings.theme")}</span>
            <select className="input" value={s.theme} onChange={(e) => update({ theme: e.target.value as Settings["theme"] })}>
              <option value="system">{t("settings.theme.system")}</option>
              <option value="light">{t("settings.theme.light")}</option>
              <option value="dark">{t("settings.theme.dark")}</option>
            </select>
          </label>
          <label className="field grow">
            <span>{t("settings.autoDelete")}</span>
            <input
              className="input"
              type="number"
              min={0}
              value={s.auto_delete_days}
              onChange={(e) => update({ auto_delete_days: Math.max(0, Number(e.target.value) || 0) })}
            />
          </label>
        </div>
        <label className="check">
          <input type="checkbox" checked={s.visible_id} onChange={(e) => update({ visible_id: e.target.checked })} />
          <span>{t("settings.visibleId")}</span>
        </label>
      </div>

      <div className="card">
        <h2>{t("guard.setting.title")}</h2>
        <label className="check">
          <input type="checkbox" checked={s.ai_guard ?? true} onChange={(e) => update({ ai_guard: e.target.checked })} />
          <span>{t("guard.setting")}</span>
        </label>
      </div>

      <div className="card">
        <h2>{t("settings.defaults")}</h2>
        <table className="list">
          <tbody>
            {meta.categories.map((c) => (
              <tr key={c.code}>
                <td style={{ width: 30 }}>
                  <input
                    type="checkbox"
                    checked={s.enabled_categories[c.code] ?? c.default_enabled}
                    onChange={(e) => update({ enabled_categories: { ...s.enabled_categories, [c.code]: e.target.checked } })}
                  />
                </td>
                <td>
                  <span className="swatch" style={{ ["--c" as string]: c.color, display: "inline-block", marginRight: 8 }} />
                  {c[lang]}
                </td>
                <td style={{ width: 200 }}>
                  <select
                    className="input"
                    value={s.default_modes[c.code] ?? "token"}
                    onChange={(e) => update({ default_modes: { ...s.default_modes, [c.code]: e.target.value as Mode } })}
                  >
                    <option value="token">{t("mode.token")}</option>
                    <option value="redact">{t("mode.redact")}</option>
                    <option value="fake">{t("mode.fake")}</option>
                  </select>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="card">
        <label className="field">
          <span>{t("settings.customTerms")}</span>
          <textarea className="input" rows={4} value={terms} onChange={(e) => setTerms(e.target.value)} />
        </label>
        <label className="field">
          <span>{t("settings.customRegex")}</span>
          <textarea className="input mono" rows={3} value={regex} onChange={(e) => setRegex(e.target.value)} />
        </label>
        <button className="btn" onClick={saveRules}>
          {t("common.save")}
        </button>
      </div>

      <div className="card">
        <h2>{t("settings.password")}</h2>
        <div className="row">
          <input className="input grow" type="password" placeholder={t("settings.oldPassword")} value={oldPw} onChange={(e) => setOldPw(e.target.value)} />
          <input className="input grow" type="password" placeholder={t("settings.newPassword")} value={newPw} onChange={(e) => setNewPw(e.target.value)} />
          <button className="btn" disabled={!oldPw || newPw.length < 8} onClick={changePw}>
            {t("settings.changePassword")}
          </button>
        </div>
        {remember !== null && (
          <label className="check">
            <input type="checkbox" checked={remember} onChange={(e) => toggleRemember(e.target.checked)} />
            <span>{t("settings.remember")}</span>
          </label>
        )}
        <button
          className="btn"
          onClick={async () => {
            await keychain.remove().catch(() => undefined);
            await call("vault.lock");
            onLocked();
          }}
        >
          🔒 {t("settings.lock")}
        </button>
      </div>

      <BackupAll />
    </div>
  );
}
