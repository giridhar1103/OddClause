import {
  Box, ChevronDown, ChevronUp, Columns2, Copy, FileSearch, Focus, GitCompareArrows, MessageSquare, Minus, PanelLeft, Plus, Search,
  SquareDashedMousePointer, Table, X,
} from "lucide-react";
import { Fragment, type PointerEvent, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { api, type DocDetail, type Quote, type Rect, type Word } from "./api";
import { type Lit, type Pane, type Selection, type Use, useStore } from "./store";

const details = new Map<string, Promise<DocDetail>>();
export function useDoc(id: string | undefined, version = ""): DocDetail | null {
  const [doc, setDoc] = useState<DocDetail | null>(null);
  useEffect(() => {
    if (!id) return;
    let gone = false;
    const key = id + version;
    if (!details.has(key)) details.set(key, api.doc(id));
    details.get(key)!.then((d) => !gone && setDoc(d)).catch(() => details.delete(key));
    return () => {
      gone = true;
    };
  }, [id, version]);
  return doc?.id === id ? doc : null;
}

export function Viewers() {
  const s = useStore();
  const refs = [useRef<HTMLDivElement>(null), useRef<HTMLDivElement>(null)];
  const driving = useRef(0);
  const sync = (from: number) => {
    if (!s.prefs.sync || s.panes.length < 2 || driving.current !== from) return;
    const [a, b] = [refs[from].current, refs[1 - from].current];
    if (a && b) b.scrollTop = (a.scrollTop / Math.max(1, a.scrollHeight - a.clientHeight)) * (b.scrollHeight - b.clientHeight);
  };
  if (!s.panes.length)
    return <div className="viewers empty"><p>Documents open here once they have been read.</p></div>;
  return (
    <div className="viewers" data-count={s.panes.length}>
      {s.panes.map((p, i) => (
        <DocPane key={i} pane={p} index={i} scroller={refs[i]} onScroll={() => sync(i)} onEnter={() => (driving.current = i)} />
      ))}
    </div>
  );
}

function DocPane({ pane, index, scroller, onScroll, onEnter }: {
  pane: Pane; index: number; scroller: React.RefObject<HTMLDivElement>; onScroll: () => void; onEnter: () => void;
}) {
  const s = useStore();
  const doc = useDoc(pane.doc);
  const [zoom, setZoom] = useState(1);
  const [page, setPage] = useState(1);
  const [draw, setDraw] = useState(false);
  const [side, setSide] = useState(false);
  const [finding, setFinding] = useState(false);
  const [hits, setHits] = useState<Quote[] | null>(null);
  const [hit, setHit] = useState(0);
  const [sel, setSel] = useState<Selection | null>(null);
  const [menu, setMenu] = useState<{ x: number; y: number } | null>(null);
  const [box, setBox] = useState<{ page: number; rect: Rect; x: number; y: number } | null>(null);
  const meta = s.doc(pane.doc);

  useEffect(() => {
    setSel(null);
    setMenu(null);
    setBox(null);
    setHits(null);
  }, [pane.doc]);

  const scrollTo = useCallback((n: number, y = 0, calm = false) => {
    const root = scroller.current;
    const el = root?.querySelector<HTMLElement>(`[data-page="${n}"]`);
    if (!root || !el) return;
    const top = el.offsetTop + y * el.offsetHeight - (y ? root.clientHeight * 0.32 : 12);
    const still = calm || window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    root.scrollTo({ top, behavior: still ? "auto" : "smooth" });
  }, [scroller]);

  // Move to the evidence once the document is laid out. A narrow pane zooms in first, so the text can be
  // read without touching anything.
  const target = pane.lit[pane.active]?.quote;
  const goal = useRef<Rect | null>(null);
  useEffect(() => {
    if (!doc) return;
    const at = target?.boxes[0];
    const width = scroller.current?.clientWidth ?? 0;
    if (at) {
      goal.current = at.rects[0];
      const wanted = width < 340 ? 2 : width < 600 ? 1.5 : 1;
      if (wanted > zoom) setZoom(wanted);
      window.requestAnimationFrame(() => {
        const root = scroller.current;
        if (root && goal.current) root.scrollLeft = Math.max(0, ((goal.current[0] + Math.min(goal.current[2], goal.current[0] + 0.5)) / 2) * root.scrollWidth - root.clientWidth / 2);
        scrollTo(at.page, at.rects[0][1]);
      });
    } else if (pane.page) scrollTo(pane.page);
  }, [doc, pane.nonce, scrollTo]);
  useEffect(() => setZoom(1), [s.panes.length]);
  useEffect(() => {
    const at = hits?.[hit]?.boxes[0];
    if (at) scrollTo(at.page, at.rects[0][1]);
  }, [hits, hit, scrollTo]);

  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).closest("input, textarea, dialog")) return;
      if (e.key === "Escape") {
        setSel(null);
        setMenu(null);
        setBox(null);
        setDraw(false);
      } else if (e.key === "c" && (e.ctrlKey || e.metaKey) && sel) {
        navigator.clipboard.writeText(sel.text);
        s.say("Copied");
      } else if (index === 0 && !e.ctrlKey && !e.metaKey && !e.altKey) {
        if (e.key === "d") setDraw((d) => !d);
        if (e.key === "s") s.setPrefs({ spotlight: !s.prefs.spotlight });
        if (e.key === "+" || e.key === "=") setZoom((z) => Math.min(3, z + 0.25));
        if (e.key === "-") setZoom((z) => Math.max(0.5, z - 0.25));
      }
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [sel, index, s]);

  const track = () => {
    onScroll();
    const root = scroller.current;
    if (!root) return;
    const mid = root.scrollTop + root.clientHeight * 0.4;
    const now = [...root.querySelectorAll<HTMLElement>("[data-page]")].filter((e) => e.offsetTop <= mid).pop();
    if (now) setPage(Number(now.dataset.page));
  };
  const disagree = (x: Selection) => {
    s.setTask({ kind: "disagree", title: "What disagrees with this?", text: x.text, origin: x });
    setMenu(null);
    s.setMobilePages(false);
  };
  const uses = useMemo(() => s.uses.filter((u) => u.quote.document === pane.doc), [s.uses, pane.doc]);

  return (
    <section className="pane" data-draw={draw} onPointerEnter={onEnter} aria-label={meta?.title ?? "Document"}>
      <div className="pane-tabs">
        {index === 0 ? (
          <div className="doc-tabs" role="tablist">
            {s.tabs.map((t) => (
              <span key={t} data-on={t === pane.doc}>
                <button role="tab" aria-selected={t === pane.doc} onClick={() => s.openDoc(t)} title={s.doc(t)?.title}>
                  {s.doc(t)?.filename.replace(/\.pdf$/i, "")}
                </button>
                {s.tabs.length > 1 && (
                  <button className="x" onClick={() => s.closeTab(t)} aria-label={`Close ${s.doc(t)?.filename}`}><X size={12} /></button>
                )}
              </span>
            ))}
          </div>
        ) : (
          <select value={pane.doc} onChange={(e) => s.openDoc(e.target.value, undefined, 1)} aria-label="Document on the right">
            {s.space.documents.filter((d) => d.status === "ready").map((d) => <option key={d.id} value={d.id}>{d.filename}</option>)}
          </select>
        )}
        {index === 1 && (
          <>
            <label className="check"><input type="checkbox" checked={s.prefs.sync} onChange={(e) => s.setPrefs({ sync: e.target.checked })} />Scroll together</label>
            <button className="icon" onClick={s.single} aria-label="Close the second document"><X size={16} /></button>
          </>
        )}
      </div>
      <div className="pane-tools">
        <button className="icon" aria-pressed={side} onClick={() => setSide(!side)} title="Pages and headings" aria-label="Pages and headings"><PanelLeft size={16} /></button>
        <span className="pager">
          <button className="icon" onClick={() => scrollTo(Math.max(1, page - 1))} aria-label="Previous page"><ChevronUp size={16} /></button>
          <span>{page} / {doc?.page_count ?? "?"}</span>
          <button className="icon" onClick={() => scrollTo(Math.min(doc?.page_count ?? 1, page + 1))} aria-label="Next page"><ChevronDown size={16} /></button>
        </span>
        <span className="pager wide-only">
          <button className="icon" onClick={() => setZoom(Math.max(0.5, zoom - 0.25))} aria-label="Zoom out"><Minus size={16} /></button>
          <button className="zoom" onClick={() => setZoom(1)} title="Fit to width">{Math.round(zoom * 100)}%</button>
          <button className="icon" onClick={() => setZoom(Math.min(3, zoom + 0.25))} aria-label="Zoom in"><Plus size={16} /></button>
        </span>
        <i />
        <button className="icon" aria-pressed={finding} onClick={() => setFinding(!finding)} title="Find in this document" aria-label="Find in this document"><Search size={16} /></button>
        <button className="icon" aria-pressed={draw} onClick={() => setDraw(!draw)} title="Draw a box to ask about it (D)" aria-label="Draw a box to ask about it"><SquareDashedMousePointer size={16} /></button>
        <button className="icon" aria-pressed={s.prefs.spotlight} onClick={() => s.setPrefs({ spotlight: !s.prefs.spotlight })} title="Spotlight the evidence (S)" aria-label="Spotlight the evidence"><Focus size={16} /></button>
        {index === 0 && s.panes.length === 1 && s.space.documents.length > 1 && (
          <button className="icon wide-only" onClick={() => s.split(s.space.documents.find((d) => d.id !== pane.doc && d.status === "ready")?.id ?? pane.doc)}
            title="Open a second document" aria-label="Open a second document"><Columns2 size={16} /></button>
        )}
      </div>
      {finding && (
        <Finder doc={pane.doc} hits={hits} hit={hit} onHits={(h) => { setHits(h); setHit(0); }} onHit={setHit}
          onClose={() => { setFinding(false); setHits(null); }} />
      )}
      <div className="pane-body">
        {side && doc && (
          <nav className="side" aria-label="Pages and headings">
            {doc.outline.length > 1 && <ul>{doc.outline.map((o) => <li key={o.start}><button onClick={() => scrollTo(o.page)}>{o.title}<small>{o.page}</small></button></li>)}</ul>}
            <div className="thumbs">
              {doc.pages.map((p) => (
                <button key={p.number} aria-current={p.number === page} onClick={() => scrollTo(p.number)}>
                  <img src={api.image(doc.id, p.number, 260)} alt="" loading="lazy" style={{ aspectRatio: `${p.width}/${p.height}` }} />
                  <small>{p.number}</small>
                </button>
              ))}
            </div>
          </nav>
        )}
        <div className="scroller" ref={scroller} onScroll={track} tabIndex={0}>
          {doc?.pages.map((p) => (
            <PageView key={p.number} doc={doc} page={p} zoom={zoom} lit={pane.lit} active={pane.active} nonce={pane.nonce}
              hits={hits} hit={hit} uses={uses} draw={draw} sel={sel?.document === doc.id ? sel : null}
              onSelect={(x) => { setSel(x); setMenu(null); setBox(null); }}
              onMenu={(x, at) => { setSel(x); setMenu(at); }}
              onBox={(b) => { setBox(b); setDraw(false); setSel(null); }} box={box?.page === p.number ? box.rect : null} />
          ))}
        </div>
      </div>
      {sel && !menu && (
        <div className="select-bar" role="toolbar" aria-label="Selected text">
          <button className="button" onClick={() => disagree(sel)}><GitCompareArrows size={15} />What disagrees with this?</button>
          <button onClick={() => { s.go("ask"); s.setTask(null); window.dispatchEvent(new CustomEvent("quote", { detail: sel.text })); }}><MessageSquare size={15} />Ask</button>
          <button onClick={() => { navigator.clipboard.writeText(sel.text); s.say("Copied"); }}><Copy size={15} />Copy</button>
          <button className="icon" onClick={() => setSel(null)} aria-label="Clear selection"><X size={15} /></button>
        </div>
      )}
      {menu && sel && <Menu at={menu} sel={sel} onClose={() => setMenu(null)} onDisagree={() => disagree(sel)} uses={uses} />}
      {box && doc && <RegionMenu doc={doc} box={box} onClose={() => setBox(null)} />}
    </section>
  );
}

function Finder({ doc, hits, hit, onHits, onHit, onClose }: {
  doc: string; hits: Quote[] | null; hit: number; onHits: (h: Quote[]) => void; onHit: (n: number) => void; onClose: () => void;
}) {
  const [q, setQ] = useState("");
  useEffect(() => {
    if (q.trim().length < 2) return onHits([]);
    const t = window.setTimeout(() => api.find(doc, q).then(onHits).catch(() => onHits([])), 220);
    return () => window.clearTimeout(t);
  }, [q, doc]);
  const n = hits?.length ?? 0;
  const move = (d: number) => n && onHit((hit + d + n) % n);
  return (
    <div className="finder">
      <input autoFocus value={q} onChange={(e) => setQ(e.target.value)} placeholder="Find in this document" aria-label="Find in this document"
        onKeyDown={(e) => { if (e.key === "Enter") move(e.shiftKey ? -1 : 1); if (e.key === "Escape") onClose(); }} />
      <small aria-live="polite">{q.trim().length < 2 ? "" : n ? `${hit + 1} of ${n}` : "No matches"}</small>
      <button className="icon" onClick={() => move(-1)} aria-label="Previous match"><ChevronUp size={15} /></button>
      <button className="icon" onClick={() => move(1)} aria-label="Next match"><ChevronDown size={15} /></button>
      <button className="icon" onClick={onClose} aria-label="Close"><X size={15} /></button>
    </div>
  );
}

// -- one page -------------------------------------------------------------------------------------

type Point = { x: number; y: number };
const inside = (p: Point, [x0, y0, x1, y1]: Rect, pad = 0) => p.x >= x0 - pad && p.x <= x1 + pad && p.y >= y0 - pad && p.y <= y1 + pad;

function PageView({ doc, page, zoom, lit, active, nonce, hits, hit, uses, draw, sel, box, onSelect, onMenu, onBox }: {
  doc: DocDetail; page: DocDetail["pages"][0]; zoom: number; lit: Lit[]; active: number; nonce: number; hits: Quote[] | null; hit: number;
  uses: Use[]; draw: boolean; sel: Selection | null; box: Rect | null; onSelect: (s: Selection | null) => void;
  onMenu: (s: Selection, at: { x: number; y: number }) => void; onBox: (b: { page: number; rect: Rect; x: number; y: number }) => void;
}) {
  const s = useStore();
  const ref = useRef<HTMLElement>(null);
  const [near, setNear] = useState(false);
  const [width, setWidth] = useState(800);
  const [lines, setLines] = useState<Word[][]>([]);
  const [drag, setDrag] = useState<{ from: Point; to: Point } | null>(null);
  const [over, setOver] = useState<Use[]>([]);
  const start = useRef<number | null>(null);
  const n = page.number;

  useEffect(() => {
    const o = new IntersectionObserver(([e]) => setNear(e.isIntersecting), { rootMargin: "900px 0px" });
    o.observe(ref.current!);
    return () => o.disconnect();
  }, []);
  useLayoutEffect(() => {
    if (near && ref.current) setWidth(ref.current.clientWidth * Math.min(2, window.devicePixelRatio || 1));
  }, [near, zoom]);
  useEffect(() => {
    if (near && !page.error) api.words(doc.id, n).then((w) => setLines(w.lines)).catch(() => {});
  }, [near, doc.id, n, page.error]);

  const words = useMemo(() => lines.flat(), [lines]);
  const at = (e: PointerEvent | React.MouseEvent): Point => {
    const r = ref.current!.getBoundingClientRect();
    return { x: (e.clientX - r.left) / r.width, y: (e.clientY - r.top) / r.height };
  };
  const wordAt = (p: Point, loose = false): number => {
    let i = words.findIndex((w) => inside(p, w.slice(2, 6) as Rect, 0.002));
    if (i < 0 && loose) {
      const line = lines.filter((l) => l.length).reduce<{ d: number; l: Word[] } | null>((b, l) => {
        const d = Math.abs(p.y - (l[0][3] + l[0][5]) / 2) + (p.x < l[0][2] - 0.1 || p.x > l[l.length - 1][4] + 0.1 ? 0.05 : 0);
        return !b || d < b.d ? { d, l } : b;
      }, null);
      const w = line?.l.reduce((b, c) => (Math.abs(p.x - (c[2] + c[4]) / 2) < Math.abs(p.x - (b[2] + b[4]) / 2) ? c : b));
      i = w ? words.indexOf(w) : -1;
    }
    return i;
  };
  const span = (i: number, j: number): Selection => {
    const part = words.slice(Math.min(i, j), Math.max(i, j) + 1);
    return { document: doc.id, start: part[0][0], end: part[part.length - 1][1], text: part.map((w) => w[6]).join(" ") };
  };
  /** The sentence around a word, so one click is enough to pick a statement. */
  const sentence = (i: number): Selection => {
    const ends = (w: Word) => /[.!?;:]["”)]?$/.test(w[6]) && !/^(\(?[a-z0-9]{1,3}\)?\.|\d+(\.\d+)*\.?|no\.|inc\.|ltd\.|co\.|corp\.)$/i.test(w[6]);
    const jump = (a: Word, b: Word) => b[3] - a[5] > (a[5] - a[3]) * 0.75 || b[2] - a[4] > 0.04;
    let a = i;
    let b = i;
    while (a > 0 && !ends(words[a - 1]) && !jump(words[a - 1], words[a])) a--;
    while (b < words.length - 1 && !ends(words[b]) && !jump(words[b], words[b + 1])) b++;
    return span(a, b);
  };

  const down = (e: PointerEvent) => {
    if (e.button !== 0) return;
    const p = at(e);
    if (draw) {
      ref.current!.setPointerCapture(e.pointerId);
      return setDrag({ from: p, to: p });
    }
    if (e.pointerType === "touch") return;
    const i = wordAt(p);
    start.current = i >= 0 ? i : null;
    if (i >= 0) ref.current!.setPointerCapture(e.pointerId);
  };
  const moved = useRef(false);
  const move = (e: PointerEvent) => {
    const p = at(e);
    if (drag) return setDrag({ ...drag, to: p });
    if (start.current !== null) {
      const j = wordAt(p, true);
      if (j >= 0 && j !== start.current) {
        moved.current = true;
        onSelect(span(start.current, j));
      }
      return;
    }
    if (uses.length) {
      const on = uses.filter((u) => u.quote.boxes.some((b) => b.page === n && b.rects.some((r) => inside(p, r, 0.003))));
      if (on.length !== over.length || on.some((u, k) => u !== over[k])) {
        setOver(on);
        const a = on.find((u) => u.kind === "answer");
        s.setHover(a ? { answer: a.id, point: a.point! } : null);
      }
    }
  };
  const up = (e: PointerEvent) => {
    if (e.button !== 0) return;
    if (drag) {
      const rect: Rect = [Math.min(drag.from.x, drag.to.x), Math.min(drag.from.y, drag.to.y), Math.max(drag.from.x, drag.to.x), Math.max(drag.from.y, drag.to.y)];
      setDrag(null);
      if (rect[2] - rect[0] > 0.01 && rect[3] - rect[1] > 0.005) onBox({ page: n, rect, x: e.clientX, y: e.clientY });
      return;
    }
    if (!moved.current) {
      const i = wordAt(at(e));
      onSelect(i >= 0 && !draw ? sentence(i) : null);
    }
    start.current = null;
    moved.current = false;
  };
  const menu = (e: React.MouseEvent) => {
    const i = wordAt(at(e), true);
    if (i < 0) return;
    e.preventDefault();
    const inSel = sel && words[i][0] >= sel.start && words[i][1] <= sel.end;
    onMenu(inSel ? sel : sentence(i), { x: e.clientX, y: e.clientY });
  };

  const here = lit.flatMap((l, i) => l.quote.boxes.filter((b) => b.page === n).map((b) => ({ ...l, rects: b.rects, i })));
  const focus = here.find((l) => l.i === active);
  const selected = sel ? words.filter((w) => w[0] < sel.end && w[1] > sel.start) : [];
  return (
    <figure ref={ref} data-page={n} className="page" style={{ width: `${zoom * 100}%`, aspectRatio: `${page.width} / ${page.height}` }}
      onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerLeave={() => { setOver([]); s.setHover(null); }} onContextMenu={menu}>
      {near && !page.error && <img src={api.image(doc.id, n, width)} alt={`Page ${n} of ${doc.page_count}`} draggable={false} />}
      {page.error && <p className="page-error">{page.error}</p>}
      {near && uses.flatMap((u, i) => u.quote.boxes.filter((b) => b.page === n).flatMap((b) => b.rects.map((r, j) => (
        <span key={`u${i}-${j}`} className="used" data-kind={u.kind} style={place(r)} />))))}
      {hits?.flatMap((q, i) => q.boxes.filter((b) => b.page === n).flatMap((b) => b.rects.map((r, j) => (
        <span key={`h${i}-${j}`} className="lit" data-mark="hit" data-active={i === hit} style={place(r)} />))))}
      {focus?.quote.cell?.page === n && focus.quote.cell.labels.map((r, i) => <span key={`c${i}`} className="cell-label" style={place(r, 0)} />)}
      {focus?.quote.cell?.page === n && <span className="cell-box" style={place(focus.quote.cell.box, 0)} />}
      {here.map((l) => (
        <Fragment key={`${nonce}-${l.i}`}>
          {l.rects.map((r, j) => (
            <span key={j} className="lit" data-mark={l.mark} data-active={l.i === active}
              style={{ ...place(r), opacity: s.prefs.strength, animationDelay: `${j * 60}ms` }} />
          ))}
          {l.label && <em className="lit-label" data-mark={l.mark} data-room={l.rects[0][0] > 0.3} style={{ left: `${l.rects[0][0] * 100}%`, top: `${(l.rects[0][0] > 0.3 ? l.rects[0][1] : l.rects[l.rects.length - 1][3]) * 100}%` }}>{l.label}</em>}
        </Fragment>
      ))}
      {selected.map((w) => <span key={w[0]} className="picked" style={place(w.slice(2, 6) as Rect, 0.15)} />)}
      {box && <span className="drawn" style={place(box, 0)} />}
      {drag && <span className="drawn" style={place([Math.min(drag.from.x, drag.to.x), Math.min(drag.from.y, drag.to.y), Math.max(drag.from.x, drag.to.x), Math.max(drag.from.y, drag.to.y)], 0)} />}
      {s.prefs.spotlight && focus && (
        <svg className="spot" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden>
          <path fillRule="evenodd" d={`M0 0H100V100H0Z ${focus.rects.map(([a, b, c, d]) => `M${a * 100 - 1} ${b * 100 - 0.5}H${c * 100 + 1}V${d * 100 + 0.5}H${a * 100 - 1}Z`).join(" ")}`} />
        </svg>
      )}
      {over.length > 0 && !sel && (
        <div className="used-tip" style={{ top: `${(over[0].quote.boxes.find((b) => b.page === n)?.rects[0][3] ?? 0) * 100}%` }}>
          {[...new Map(over.map((u) => [u.id, u])).values()].slice(0, 3).map((u) => (
            <button key={u.id} onPointerDown={(e) => e.stopPropagation()} onPointerUp={(e) => e.stopPropagation()}
              onClick={() => { s.setTask(null); s.go(u.kind === "finding" ? "investigate" : "ask", u.id); }}>
              <b>{u.kind === "finding" ? "Finding" : "Answer"}</b> {u.label}
            </button>
          ))}
        </div>
      )}
      <figcaption>{n}{page.ocr && " (scanned)"}</figcaption>
    </figure>
  );
}

function place([x0, y0, x1, y1]: Rect, pad = 0.25) {
  return { left: `${x0 * 100 - pad}%`, top: `${y0 * 100 - pad / 3}%`, width: `${(x1 - x0) * 100 + pad * 2}%`, height: `${(y1 - y0) * 100 + (pad * 2) / 3}%` };
}

// -- menus ------------------------------------------------------------------------------------------

function Menu({ at, sel, onClose, onDisagree, uses }: {
  at: { x: number; y: number }; sel: Selection; onClose: () => void; onDisagree: () => void; uses: Use[];
}) {
  const s = useStore();
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    ref.current?.querySelector("button")?.focus();
    const away = (e: Event) => !ref.current?.contains(e.target as Node) && onClose();
    window.addEventListener("pointerdown", away);
    return () => window.removeEventListener("pointerdown", away);
  }, [onClose]);
  const about = [...new Map(uses.filter((u) => u.quote.start < sel.end && u.quote.end > sel.start).map((u) => [u.id, u])).values()];
  const item = (icon: React.ReactNode, label: string, run: () => void) => (
    <button role="menuitem" onClick={() => { run(); onClose(); }}>{icon}{label}</button>
  );
  return (
    <div className="menu" role="menu" ref={ref} style={{ left: Math.min(at.x, window.innerWidth - 290), top: Math.min(at.y, window.innerHeight - 260) }}>
      <p>{sel.text.slice(0, 90)}{sel.text.length > 90 && "..."}</p>
      {item(<GitCompareArrows size={15} />, "Find everything that disagrees with this", onDisagree)}
      {item(<MessageSquare size={15} />, "Ask about this", () => { s.go("ask"); s.setTask(null); window.setTimeout(() => window.dispatchEvent(new CustomEvent("quote", { detail: sel.text })), 60); })}
      {item(<FileSearch size={15} />, "Check if this is true in the other documents", () => { s.go("verify"); s.setTask(null); window.setTimeout(() => window.dispatchEvent(new CustomEvent("check", { detail: sel.text })), 60); })}
      {item(<Copy size={15} />, "Copy", () => { navigator.clipboard.writeText(sel.text); s.say("Copied"); })}
      {about.slice(0, 3).map((u) => (
        <button key={u.id} role="menuitem" onClick={() => { s.go(u.kind === "finding" ? "investigate" : "ask", u.id); onClose(); }}>
          <i className="dot" data-kind={u.kind} />{u.label}
        </button>
      ))}
    </div>
  );
}

const ACTIONS: [string, string][] = [
  ["explain", "Explain this"], ["summarise", "Summarise this"], ["disagree", "Check for conflicts"], ["similar", "Find similar text"],
  ["table", "Copy as a table"], ["numbers", "Check these numbers"], ["excel", "Save as Excel"], ["translate", "Translate this"],
];

function RegionMenu({ doc, box, onClose }: { doc: DocDetail; box: { page: number; rect: Rect; x: number; y: number }; onClose: () => void }) {
  const s = useStore();
  const [busy, setBusy] = useState("");
  const [out, setOut] = useState<{ action: string; reply: Awaited<ReturnType<typeof api.region>> } | null>(null);
  const [error, setError] = useState("");
  const [language, setLanguage] = useState("Spanish");
  const run = async (action: string) => {
    setError("");
    setBusy(action);
    try {
      if (action === "excel") {
        const r = await fetch(`./api/documents/${doc.id}/region`, {
          method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ page: box.page, rect: box.rect, action }),
        });
        if (!r.ok) throw new Error((await r.json()).detail);
        const a = document.createElement("a");
        a.href = URL.createObjectURL(await r.blob());
        a.download = "table.xlsx";
        a.click();
      } else if (action === "disagree") {
        const r = await api.region(doc.id, { page: box.page, rect: box.rect, action: "text" });
        if (!r.text || r.text.length < 3) throw new Error("No text was found in this box.");
        s.setTask({ kind: "disagree", title: "What disagrees with this?", text: r.text.slice(0, 1400), origin: r.span ?? undefined });
        s.setMobilePages(false);
        onClose();
      } else {
        const reply = await api.region(doc.id, { page: box.page, rect: box.rect, action, language });
        if (action === "table" && reply.rows?.length) {
          navigator.clipboard.writeText(reply.markdown ?? "").catch(() => {});
          s.say("Copied as a table");
        }
        setOut({ action, reply });
      }
    } catch (e) {
      setError((e as Error).message);
    }
    setBusy("");
  };
  const r = out?.reply;
  return (
    <div className="region" style={{ left: Math.max(12, Math.min(box.x - 150, window.innerWidth - 372)), top: Math.max(60, Math.min(box.y + 10, window.innerHeight - 330)) }} role="dialog" aria-label="Selected area">
      <header><Box size={15} />Page {box.page}, selected area<button className="icon" onClick={onClose} aria-label="Close"><X size={15} /></button></header>
      {!out && (
        <div className="region-actions">
          {ACTIONS.map(([k, label]) => <button key={k} disabled={Boolean(busy)} data-busy={busy === k} onClick={() => run(k)}>{k === "table" && <Table size={14} />}{label}</button>)}
          <label>Language<input value={language} onChange={(e) => setLanguage(e.target.value)} /></label>
        </div>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      {r && (
        <div className="region-out">
          {r.reply && <p>{r.reply}</p>}
          {r.from_picture && <small>Read from the picture, so check it against the page.</small>}
          {r.rows && (r.rows.length ? <div className="wide"><table><tbody>{r.rows.map((row, i) => <tr key={i}>{row.map((c, j) => <td key={j}>{c}</td>)}</tr>)}</tbody></table></div> : <p>No table was found in this box.</p>)}
          {out.action === "numbers" && r.rows?.length ? (
            r.sums?.length ? r.sums.map((x) => <p key={x.column} className="error">The "{x.column}" column says {x.stated}, but {x.formula} = {x.added}.</p>)
              : <p>Every total that could be checked adds up.</p>
          ) : null}
          {r.items?.map((q, i) => <button className="hitrow" key={i} onClick={() => s.open([{ quote: q, mark: "active" }])}><b>{q.title}, page {q.page}</b>{q.text}</button>)}
          {out.action === "explain" && !r.reply && <p>No text was found in this box.</p>}
          <button className="link" onClick={() => setOut(null)}>Back to actions</button>
        </div>
      )}
    </div>
  );
}
