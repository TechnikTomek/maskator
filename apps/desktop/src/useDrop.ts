import { useEffect, useRef, useState } from "react";
import { getCurrentWebview } from "@tauri-apps/api/webview";

/** Przeciągnij i upuść plików z Eksploratora Windows (Tauri podaje pełne ścieżki). */
export function useFileDrop(onDrop: (paths: string[]) => void) {
  const [over, setOver] = useState(false);
  const cb = useRef(onDrop);
  cb.current = onDrop;
  useEffect(() => {
    let unlisten: (() => void) | undefined;
    let alive = true;
    if (!("__TAURI_INTERNALS__" in window)) return; // podgląd w przeglądarce (dev)
    getCurrentWebview()
      .onDragDropEvent((event) => {
        const p = event.payload;
        if (p.type === "enter" || p.type === "over") setOver(true);
        else if (p.type === "leave") setOver(false);
        else if (p.type === "drop") {
          setOver(false);
          if (p.paths.length) cb.current(p.paths);
        }
      })
      .then((fn) => {
        if (alive) unlisten = fn;
        else fn();
      })
      .catch(() => undefined);
    return () => {
      alive = false;
      unlisten?.();
    };
  }, []);
  return over;
}
