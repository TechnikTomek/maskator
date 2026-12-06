import { useContext, useEffect, useMemo, useRef, useState, MouseEvent as RMouseEvent, ReactNode } from "react";
import { call, DocView, EntityView, Meta, Mode, Snapshot, Unit } from "../rpc";
import { errorText, I18nContext, useT } from "../i18n";

type Pop =
  | { kind: "select"; x: number; y: number; doc: string; unit: string; start: number; end: number; text: string }
  | { kind: "occ"; x: number; y: number; oid: string; eid: string };

const MODES: Mode[] = ["token", "redact", "fake"];

export default function Editor({
  meta,
  snap,
  setSnap,
  goExport,
  goStart,
}: {
  meta: Meta;
  snap: Snapshot;
  setSnap: (s: Snapshot) => void;
  goExport: () => void;
  goStart: () => void;
}) {
  const t = useT();
  const lang = useContext(I18nContext);
  const jobId = snap.job_id!;
  const docs = snap.docs ?? [];
  const [active, setActive] = useState(docs[0]?.id);
  const [selected, setSelected] = useState<string | null>(null);
  const [pop, setPop] = useState<Pop | null>(null);
  const [filter, setFilter] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const bodyRef = useRef<HTMLDivElement>(null);

  const cats = useMemo(() => Object.fromEntries(meta.categories.map((c) => [c.code, c])), [meta.categories]);
  const ents = useMemo(() => Object.fromEntries(snap.entities.map((e) => [e.id, e])), [snap.entities]);
  const doc = docs.find((d) => d.id === active) ?? docs[0];

  useEffect(() => {
    if (!docs.find((d) => d.id === active)) setActive(docs[0]?.id);
  }, [docs, active]);

  const run = async (method: string, params: Record<string, unknown>) => {
    setErr(null);
    try {
      setSnap(await call<Snapshot>(method, { job_id: jobId, ...params }));
      if (method === "job.mark") window.getSelection()?.removeAllRanges();
    } catch (e) {
      setErr(errorText(lang, e));
    }
    setPop(null);
  };

  // ---- zaznaczanie tekstu myszką (lewy przycisk)
  // Nasłuch na całym dokumencie: zaznaczenie może skończyć się poza obszarem tekstu.
  useEffect(() => {
    const onMouseUp = (e: MouseEvent) => {
      if (e.button !== 0 || (e.target as Element | null)?.closest?.(".pop")) return;
      const body = bodyRef.current;
      const sel = window.getSelection();
      if (!body || !sel || sel.isCollapsed || !sel.rangeCount) return;
      const range = sel.getRangeAt(0);
      if (!body.contains(range.commonAncestorContainer)) return;
      const elOf = (n: Node) => (n.nodeType === 1 ? (n as Element) : n.parentElement);
      const u1 = elOf(range.startContainer)?.closest("[data-unit]");
      const u2 = elOf(range.endContainer)?.closest("[data-unit]");
      if (!u1 || u1 !== u2) return;
      const offset = (node: Node, off: number) => {
        const r = document.createRange();
        r.setStart(u1, 0);
        r.setEnd(node, off);
        return r.toString().length;
      };
      const start = offset(range.startContainer, range.startOffset);
      const end = offset(range.endContainer, range.endOffset);
      const text = range.toString();
      if (!text.trim() || end <= start) return;
      setPop({
        kind: "select",
        x: Math.max(8, Math.min(e.clientX, window.innerWidth - 320)),
        y: Math.max(8, Math.min(e.clientY + 12, window.innerHeight - 360)),
        doc: (u1 as HTMLElement).dataset.doc!,
        unit: (u1 as HTMLElement).dataset.unit!,
        start,
        end,
        text,
      });
    };
    document.addEventListener("mouseup", onMouseUp);
    return () => document.removeEventListener("mouseup", onMouseUp);
  }, []);

  // Kliknięcie obok zamyka okienko – ale nie „kliknięcie”, które przeglądarka wysyła
  // zaraz po puszczeniu przycisku na końcu zaznaczania (wtedy okienko znikało od razu).
  const closePopOnClick = () => {
    const sel = window.getSelection();
    if (sel && !sel.isCollapsed) return;
    setPop(null);
  };

  const onHlClick = (e: RMouseEvent, oid: string, eid: string) => {
    e.stopPropagation();
    if (!window.getSelection()?.isCollapsed) return;
    setSelected(eid);
    setPop({ kind: "occ", x: Math.min(e.clientX, window.innerWidth - 320), y: Math.min(e.clientY + 12, window.innerHeight - 260), oid, eid });
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setPop(null);
      if (e.key === "Delete" && pop?.kind === "occ") run("job.unmark", { oid: pop.oid });
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  // przewiń do pierwszego wystąpienia zaznaczonej encji
  useEffect(() => {
    if (!selected || !bodyRef.current) return;
    const el = bodyRef.current.querySelector(`[data-eid="${selected}"]`);
    el?.scrollIntoView({ block: "center", behavior: "smooth" });
  }, [selected, active]);

  const renderUnit = (u: Unit, docId: string, inline = false): ReactNode => {
    const parts: ReactNode[] = [];
    let pos = 0;
    for (const o of u.occ) {
      if (o.start < pos) continue;
      if (o.start > pos) parts.push(u.text.slice(pos, o.start));
      const ent = ents[o.eid];
      const color = cats[ent?.category]?.color ?? "#888";
      const cls = ["hl", !ent?.enabled ? "off" : "", ent?.mode === "redact" && ent.enabled ? "redact" : "", selected === o.eid ? "sel" : ""].join(" ");
      parts.push(
        <span
          key={o.oid}
          className={cls}
          data-eid={o.eid}
          style={{ ["--c" as string]: color }}
          title={`${cats[ent?.category]?.[lang] ?? ""} → ${ent?.preview ?? ""}`}
          onClick={(e) => onHlClick(e, o.oid, o.eid)}
        >
          {u.text.slice(o.start, o.end)}
        </span>,
      );
      pos = o.end;
    }
    if (pos < u.text.length) parts.push(u.text.slice(pos));
    const Tag = inline ? "span" : "div";
    return (
      <Tag className={inline ? "" : "unit"} data-unit={u.id} data-doc={docId}>
        {parts.length ? parts : "​"}
      </Tag>
    );
  };

  const groups = useMemo(() => {
    const f = filter.trim().toLowerCase();
    const out: { cat: string; items: EntityView[] }[] = [];
    for (const e of snap.entities) {
      if (f && !e.label.toLowerCase().includes(f) && !e.preview.toLowerCase().includes(f)) continue;
      let g = out.find((x) => x.cat === e.category);
      if (!g) out.push((g = { cat: e.category, items: [] }));
      g.items.push(e);
    }
    return out;
  }, [snap.entities, filter]);

  if (!docs.length) {
    return (
      <div className="page">
        <p>{t("editor.empty")}</p>
        <button className="btn" onClick={goStart}>
          {t("editor.addFiles")}
        </button>
      </div>
    );
  }

  return (
    <div className="page wide" onClick={closePopOnClick}>
      <div className="row" style={{ marginBottom: 12 }}>
        <h1 className="grow">{t("nav.editor")}</h1>
        <span className="muted small">{t("editor.selectHint")}</span>
        <button className="btn" onClick={goStart}>
          + {t("editor.addFiles")}
        </button>
        <button className="btn primary" onClick={goExport}>
          {t("editor.toExport")} →
        </button>
      </div>
      {err && <div className="alert err">{err}</div>}
      <div className="editor">
        <section className="doc-pane">
          <div className="tabs">
            {docs.map((d) => (
              <button key={d.id} className={"tab" + (d.id === doc?.id ? " active" : "")} onClick={() => setActive(d.id)}>
                {d.name}
                {docs.length > 1 && (
                  <span
                    className="x"
                    title={t("common.remove")}
                    onClick={(e) => {
                      e.stopPropagation();
                      run("job.remove_file", { doc_id: d.id });
                    }}
                  >
                    ✕
                  </span>
                )}
              </button>
            ))}
          </div>
          <div className="doc-body" ref={bodyRef}>
            {doc && <DocBody doc={doc} renderUnit={renderUnit} t={t} />}
          </div>
        </section>

        <aside className="side" onClick={(e) => e.stopPropagation()}>
          <input className="input" placeholder={t("editor.filter")} value={filter} onChange={(e) => setFilter(e.target.value)} />
          <div className="ent-list">
            {groups.map((g) => {
              const c = cats[g.cat];
              const allOff = g.items.every((i) => !i.enabled);
              const modes = new Set(g.items.map((i) => i.mode));
              return (
                <div key={g.cat}>
                  <div className="cat-head" style={{ ["--c" as string]: c?.color }}>
                    <input
                      type="checkbox"
                      checked={!allOff}
                      onChange={(e) => run("job.set_enabled", { enabled: e.target.checked, category: g.cat })}
                      title={t("editor.allCategory")}
                    />
                    <span className="swatch" />
                    <span className="grow">{c?.[lang] ?? g.cat}</span>
                    <ModeSeg value={modes.size === 1 ? [...modes][0] : null} onChange={(m) => run("job.set_mode", { mode: m, category: g.cat })} />
                  </div>
                  {g.items.map((e) => (
                    <div
                      key={e.id}
                      className={"ent" + (selected === e.id ? " sel" : "")}
                      onClick={() => {
                        setSelected(e.id);
                        const d = docs.find((dd) => dd.units.some((u) => u.occ.some((o) => o.eid === e.id)));
                        if (d) setActive(d.id);
                      }}
                    >
                      <input
                        type="checkbox"
                        checked={e.enabled}
                        onClick={(ev) => ev.stopPropagation()}
                        onChange={(ev) => run("job.set_enabled", { enabled: ev.target.checked, eids: [e.id] })}
                      />
                      <div style={{ minWidth: 0 }}>
                        <div className="lbl" title={e.label}>
                          {e.label}
                        </div>
                        <div className="rep" title={e.preview}>
                          → {e.enabled ? e.preview : t("editor.off")}
                        </div>
                      </div>
                      <div className="row" style={{ gap: 6 }}>
                        <span className="count" title={t("editor.occurrences")}>
                          {e.count}
                        </span>
                        <ModeSeg small value={e.mode} onChange={(m) => run("job.set_mode", { mode: m, eids: [e.id] })} />
                      </div>
                    </div>
                  ))}
                </div>
              );
            })}
          </div>
          <div className="legend card" style={{ margin: 0, padding: 12 }}>
            <div>
              <b>T</b> {t("mode.token")} – {t("mode.token.hint")}
            </div>
            <div style={{ color: "var(--danger)" }}>
              <b>Z</b> {t("mode.redact")} – {t("mode.redact.hint")}
            </div>
            <div>
              <b>F</b> {t("mode.fake")} – {t("mode.fake.hint")}
            </div>
          </div>
        </aside>
      </div>

      {pop && (
        <div className="pop" style={{ left: pop.x, top: pop.y }} onClick={(e) => e.stopPropagation()} onMouseUp={(e) => e.stopPropagation()}>
          {pop.kind === "select" ? (
            <>
              <div className="small muted" style={{ marginBottom: 6 }}>
                {t("editor.mark")}: <b style={{ color: "var(--text)" }}>{pop.text.slice(0, 60)}</b>
              </div>
              <div className="cats">
                {meta.categories.map((c) => (
                  <button key={c.code} onClick={() => run("job.mark", { doc_id: pop.doc, unit_id: pop.unit, start: pop.start, end: pop.end, category: c.code })}>
                    <span className="swatch" style={{ ["--c" as string]: c.color }} />
                    {c[lang]}
                  </button>
                ))}
              </div>
            </>
          ) : (
            (() => {
              const e = ents[pop.eid];
              if (!e) return null;
              return (
                <>
                  <div style={{ marginBottom: 4 }}>
                    <span className="swatch" style={{ ["--c" as string]: cats[e.category]?.color, display: "inline-block", marginRight: 6 }} />
                    <b>{e.label}</b>
                  </div>
                  <div className="small muted" style={{ marginBottom: 8 }}>
                    {cats[e.category]?.[lang]} · {e.count} {t("editor.occurrences")} · → <code>{e.preview}</code>
                  </div>
                  <ModeSeg value={e.mode} onChange={(m) => run("job.set_mode", { mode: m, eids: [e.id] })} labels />
                  <div style={{ display: "grid", gap: 6, marginTop: 10 }}>
                    <button className="btn sm" onClick={() => run("job.unmark", { oid: pop.oid })}>
                      {t("editor.unmarkOne")} <kbd className="small muted">Del</kbd>
                    </button>
                    <button className="btn sm danger" onClick={() => run("job.unmark", { eid: e.id })}>
                      {t("editor.unmarkAll")}
                    </button>
                  </div>
                </>
              );
            })()
          )}
        </div>
      )}
    </div>
  );
}

function ModeSeg({ value, onChange, small, labels }: { value: Mode | null; onChange: (m: Mode) => void; small?: boolean; labels?: boolean }) {
  const t = useT();
  const short: Record<Mode, string> = { token: "T", redact: "Z", fake: "F" };
  return (
    <div className="seg" onClick={(e) => e.stopPropagation()} style={small ? { transform: "scale(0.92)" } : undefined}>
      {MODES.map((m) => (
        <button key={m} className={(value === m ? "on " : "") + m} title={`${t(`mode.${m}` as const)} – ${t(`mode.${m}.hint` as const)}`} onClick={() => onChange(m)}>
          {labels ? t(`mode.${m}` as const) : short[m]}
        </button>
      ))}
    </div>
  );
}

function colName(i: number) {
  let s = "";
  i += 1;
  while (i > 0) {
    const m = (i - 1) % 26;
    s = String.fromCharCode(65 + m) + s;
    i = Math.floor((i - 1) / 26);
  }
  return s;
}

function DocBody({
  doc,
  renderUnit,
  t,
}: {
  doc: DocView;
  renderUnit: (u: Unit, docId: string, inline?: boolean) => ReactNode;
  t: ReturnType<typeof useT>;
}) {
  const byId = useMemo(() => Object.fromEntries(doc.units.map((u) => [u.id, u])), [doc.units]);

  if (doc.layout?.type === "sheets") {
    const used = new Set<string>();
    doc.layout.sheets.forEach((s) => s.rows.forEach((r) => r.forEach((c) => c.unit && used.add(c.unit))));
    const others = doc.units.filter((u) => !used.has(u.id));
    return (
      <>
        {doc.layout.sheets.map((s) => {
          const maxCols = Math.max(0, ...s.rows.map((r) => r.length));
          return (
            <div key={s.name} style={{ marginBottom: 24 }}>
              <h3>{s.name}</h3>
              <table className="sheet">
                <tbody>
                  {s.rows.map((r, i) => (
                    <tr key={i}>
                      <td className="rownum">{r[0]?.ref.replace(/[A-Z]+/, "") || i + 1}</td>
                      {r.map((c) => (
                        <td key={c.ref} title={c.ref}>
                          {c.unit && byId[c.unit] ? renderUnit(byId[c.unit], doc.id, true) : c.value}
                        </td>
                      ))}
                      {Array.from({ length: maxCols - r.length }).map((_, k) => (
                        <td key={`e${k}`} />
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          );
        })}
        {others.length > 0 && <OtherUnits units={others} renderUnit={renderUnit} docId={doc.id} title={t("editor.metadata")} />}
      </>
    );
  }

  if (doc.layout?.type === "sections") {
    const used = new Set(doc.layout.sections.flatMap((s) => s.units));
    const others = doc.units.filter((u) => !used.has(u.id));
    return (
      <>
        {doc.layout.sections.map((s, i) => (
          <section key={i} className={doc.format === "pptx" ? "slide-card" : "doc-section"}>
            <h3>{s.title}</h3>
            {s.units
              .map((id) => byId[id])
              .filter(Boolean)
              .map((u) => (
                <div key={u.id} className={u.loc.includes("notatki") ? "notes" : u.preview ? "" : "hidden-unit"}>
                  {!u.preview && <span className="muted small">{u.loc.split(" • ").slice(-1)[0]}: </span>}
                  {renderUnit(u, doc.id, !u.preview)}
                </div>
              ))}
          </section>
        ))}
        {others.length > 0 && <OtherUnits units={others} renderUnit={renderUnit} docId={doc.id} title={t("editor.metadata")} />}
      </>
    );
  }

  if (doc.format === "csv") {
    const grid: Record<number, Record<number, Unit>> = {};
    let maxC = 0;
    for (const u of doc.units) {
      const m = /^R(\d+)C(\d+)$/.exec(u.id);
      if (!m) continue;
      const r = +m[1];
      const c = +m[2];
      (grid[r] ??= {})[c] = u;
      maxC = Math.max(maxC, c);
    }
    return (
      <table className="sheet">
        <thead>
          <tr>
            <th />
            {Array.from({ length: maxC + 1 }).map((_, c) => (
              <th key={c}>{colName(c)}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {Object.keys(grid)
            .map(Number)
            .sort((a, b) => a - b)
            .map((r) => (
              <tr key={r}>
                <td className="rownum">{r + 1}</td>
                {Array.from({ length: maxC + 1 }).map((_, c) => (
                  <td key={c}>{grid[r][c] ? renderUnit(grid[r][c], doc.id, true) : null}</td>
                ))}
              </tr>
            ))}
        </tbody>
      </table>
    );
  }

  const main = doc.units.filter((u) => u.preview);
  const hidden = doc.units.filter((u) => !u.preview);
  return (
    <>
      {main.map((u) => (
        <div key={u.id}>{renderUnit(u, doc.id)}</div>
      ))}
      {hidden.length > 0 && <OtherUnits units={hidden} renderUnit={renderUnit} docId={doc.id} title={t("editor.metadata")} />}
    </>
  );
}

function OtherUnits({ units, renderUnit, docId, title }: { units: Unit[]; renderUnit: (u: Unit, d: string, inline?: boolean) => ReactNode; docId: string; title: string }) {
  return (
    <div style={{ marginTop: 18 }}>
      <h3>{title}</h3>
      {units.map((u) => (
        <div key={u.id} className="unit-meta">
          <span className="muted small">{u.loc}</span>
          {renderUnit(u, docId, true)}
        </div>
      ))}
    </div>
  );
}
