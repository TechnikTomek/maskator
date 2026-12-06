import { useState } from "react";

// Specjalna kopia: powitanie przy pierwszym uruchomieniu programu.
const KEY = "maskator.greeting.shown";

export default function Greeting() {
  const [open, setOpen] = useState(() => {
    try {
      return localStorage.getItem(KEY) !== "1";
    } catch {
      return true;
    }
  });
  if (!open) return null;
  const close = () => {
    try {
      localStorage.setItem(KEY, "1");
    } catch {
      /* brak zapisu – powitanie pokaże się ponownie, nic złego */
    }
    setOpen(false);
  };
  return (
    <div className="greeting-overlay" role="dialog" aria-modal="true" aria-labelledby="greeting-title">
      <div className="greeting-card">
        <div className="greeting-heart" aria-hidden="true">❤️</div>
        <h1 id="greeting-title">Hej Karolina Pariaszewska Dobosz</h1>
        <p>Najlepsza mamo Tomka</p>
        <button className="btn primary" autoFocus onClick={close}>
          Dziękuję!
        </button>
      </div>
    </div>
  );
}
