import { FormEvent, useEffect, useState } from "react";
import { call, guard, keychain, VaultStatus } from "../rpc";
import { errorText, I18nContext, useT } from "../i18n";
import { useContext } from "react";

export default function VaultGate({ vault, onUnlocked, aiGuard }: { vault: VaultStatus; onUnlocked: () => void; aiGuard: boolean }) {
  const t = useT();
  const lang = useContext(I18nContext);
  const [pw, setPw] = useState("");
  const [pw2, setPw2] = useState("");
  const [remember, setRemember] = useState(true);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [tryingKeychain, setTryingKeychain] = useState(vault.initialized);
  const [askGuard, setAskGuard] = useState(false); // krok po utworzeniu sejfu
  const [guardOn, setGuardOn] = useState(aiGuard);

  // próba automatycznego odblokowania kluczem z Menedżera poświadczeń
  useEffect(() => {
    if (!vault.initialized) return;
    (async () => {
      try {
        const key = await keychain.get();
        if (key) {
          await call("vault.unlock_key", { key });
          onUnlocked();
          return;
        }
      } catch {
        await keychain.remove().catch(() => undefined);
      }
      setTryingKeychain(false);
    })();
  }, [vault.initialized, onUnlocked]);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setErr(null);
    if (pw.length < 8) return setErr(t("vault.short"));
    if (!vault.initialized && pw !== pw2) return setErr(t("vault.mismatch"));
    setBusy(true);
    try {
      const res = await call<{ key: string }>(vault.initialized ? "vault.unlock" : "vault.init", { password: pw });
      if (remember) await keychain.set(res.key).catch(() => undefined);
      if (vault.initialized) onUnlocked();
      else setAskGuard(true);
    } catch (e2) {
      setErr(errorText(lang, e2));
    } finally {
      setBusy(false);
    }
  };

  const finishSetup = async () => {
    setBusy(true);
    await call("settings.update", { patch: { ai_guard: guardOn } }).catch(() => undefined);
    await guard.set(guardOn).catch(() => undefined);
    setBusy(false);
    onUnlocked();
  };

  if (askGuard) {
    return (
      <div className="gate">
        <div className="card">
          <div className="brand" style={{ padding: "0 0 14px" }}>
            <div className="brand-mark">
              <i />
            </div>
            Maskator
          </div>
          <h2>{t("guard.setup.title")}</h2>
          <p className="muted">{t("guard.setup.text")}</p>
          <label className="check">
            <input type="radio" name="guard" checked={guardOn} onChange={() => setGuardOn(true)} />
            <span>{t("guard.setup.on")}</span>
          </label>
          <label className="check">
            <input type="radio" name="guard" checked={!guardOn} onChange={() => setGuardOn(false)} />
            <span>{t("guard.setup.off")}</span>
          </label>
          <button
            className="btn primary"
            disabled={busy}
            onClick={finishSetup}
            style={{ width: "100%", justifyContent: "center", marginTop: 8 }}
          >
            {busy && <span className="spinner" />}
            {t("guard.setup.next")}
          </button>
        </div>
      </div>
    );
  }

  if (tryingKeychain) {
    return (
      <div className="gate">
        <span className="spinner" />
      </div>
    );
  }

  return (
    <div className="gate">
      <form className="card" onSubmit={submit}>
        <div className="brand" style={{ padding: "0 0 14px" }}>
          <div className="brand-mark">
            <i />
          </div>
          Maskator
        </div>
        <h2>{vault.initialized ? t("vault.unlock.title") : t("vault.setup.title")}</h2>
        {!vault.initialized && <p className="muted">{t("vault.setup.text")}</p>}
        {err && <div className="alert err">{err}</div>}
        <label className="field">
          <span>{t("vault.password")}</span>
          <input className="input" type="password" autoFocus value={pw} onChange={(e) => setPw(e.target.value)} />
        </label>
        {!vault.initialized && (
          <label className="field">
            <span>{t("vault.password2")}</span>
            <input className="input" type="password" value={pw2} onChange={(e) => setPw2(e.target.value)} />
          </label>
        )}
        <label className="check">
          <input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} />
          <span>{t("vault.remember")}</span>
        </label>
        <button className="btn primary" disabled={busy} style={{ width: "100%", justifyContent: "center", marginTop: 8 }}>
          {busy && <span className="spinner" />}
          {vault.initialized ? t("vault.unlock") : t("vault.create")}
        </button>
      </form>
    </div>
  );
}
