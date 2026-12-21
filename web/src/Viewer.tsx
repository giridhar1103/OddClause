import {
  ChevronDown, ChevronUp, Columns2, Copy, FileSearch, Focus, GitCompareArrows, MessageSquare, Minus, PanelLeft, Plus, Search,
  SquareDashedMousePointer, X,
} from "lucide-react";
import { Fragment, memo, type PointerEvent, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { api, type Block, type BlockType, type DocDetail, type PageData, type Quote, type Rect, type Word } from "./api";
import { type Lit, type Pane, type Selection, setHover, type Use, useStore } from "./store";
import { Pick } from "./Pick";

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
  const region = s.task?.region?.document === pane.doc ? s.task.region : null;
  const meta = s.doc(pane.doc);

  useEffect(() => {
    setSel(null);
    setMenu(null);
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
      setZoom((z) => (s.panes.length > 1 ? wanted : Math.max(z, wanted)));
      window.requestAnimationFrame(() => {
        const root = scroller.current;
        if (root && goal.current) root.scrollLeft = Math.max(0, ((goal.current[0] + Math.min(goal.current[2], goal.current[0] + 0.5)) / 2) * root.scrollWidth - root.clientWidth / 2);
        scrollTo(at.page, at.rects[0][1]);
      });
    } else if (pane.page) scrollTo(pane.page);
  }, [doc, pane.nonce, scrollTo]);
  useEffect(() => { if (s.panes.length === 1 && (scroller.current?.clientWidth ?? 0) >= 600) setZoom(1); }, [s.panes.length]);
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
  const marks = usePageMarks(pane.lit, uses, hits);
  // Pages are given one object that never changes and always calls the newest handlers.
  const on = useRef<PageHandlers>(null!);
  on.current = {
    select: (x) => { setSel(x); setMenu(null); },
    menu: (x, at) => { setSel(x); setMenu(at); },
    area: (n, rect) => {
      setSel(null);
      s.setTask({ kind: "region", title: "Selected area", text: "", region: { document: pane.doc, page: n, rect } });
      s.setMobilePages(false);
    },
    openUse: (u) => { s.setTask(null); s.go(u.kind === "finding" ? "investigate" : "ask", u.id); },
  };

  return (
    <section className="pane" data-draw={draw} onPointerEnter={onEnter} aria-label={meta?.title ?? "Document"}>
      <div className="pane-bar">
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
          <Pick className="doc-pick" label="Right" value={pane.doc} onChange={(v) => s.openDoc(v, undefined, 1)}
            choices={s.space.documents.filter((d) => d.status === "ready").map((d) => ({ value: d.id, label: d.filename.replace(/\.pdf$/i, "") }))} />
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
        <button className="tool" aria-pressed={draw} onClick={() => { setDraw(!draw); setSel(null); }} title="Pick a table, paragraph or any area (D)"><SquareDashedMousePointer size={16} /><span>Select area</span></button>
        <button className="icon" aria-pressed={s.prefs.spotlight} onClick={() => s.setPrefs({ spotlight: !s.prefs.spotlight })} title="Spotlight the evidence (S)" aria-label="Spotlight the evidence"><Focus size={16} /></button>
        {index === 0 && s.panes.length === 1 && s.space.documents.length > 1 && (
          <button className="icon wide-only" onClick={() => s.split(s.space.documents.find((d) => d.id !== pane.doc && d.status === "ready")?.id ?? pane.doc)}
            title="Open a second document" aria-label="Open a second document"><Columns2 size={16} /></button>
        )}
      </div>
      </div>
      {finding && (
        <Finder doc={pane.doc} hits={hits} hit={hit} onHits={(h) => { setHits(h); setHit(0); }} onHit={setHit}
          onClose={() => { setFinding(false); setHits(null); }} />
      )}
      {draw && (
        <div className="area-hint" role="status">
          <span>Click a block, or drag a box around several.</span>
          {(["table", "heading", "paragraph", "list", "figure"] as BlockType[]).map((t) => <i key={t} data-type={t}>{NAMES[t]}</i>)}
          <button className="link" onClick={() => setDraw(false)}>Done</button>
        </div>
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
            <PageView key={p.number} docId={doc.id} count={doc.page_count} page={p} zoom={zoom} marks={marks(p.number)} active={pane.active} nonce={pane.nonce}
              hit={hit} area={draw} sel={sel} chosen={region?.page === p.number ? region.rect : null} strength={s.prefs.strength} spotlight={s.prefs.spotlight} on={on} />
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
const between = (a: Point, b: Point): Rect => [Math.min(a.x, b.x), Math.min(a.y, b.y), Math.max(a.x, b.x), Math.max(a.y, b.y)];

/** The blocks a box means, by the same rule the server uses. */
function pick(blocks: Block[], rect: Rect): Block[] {
  const share = ([x0, y0, x1, y1]: Rect) =>
    (Math.max(0, Math.min(x1, rect[2]) - Math.max(x0, rect[0])) * Math.max(0, Math.min(y1, rect[3]) - Math.max(y0, rect[1]))) / Math.max(1e-9, (x1 - x0) * (y1 - y0));
  const hit = blocks.filter((b) => share(b.box) > 0.45);
  if (hit.length) return hit;
  const mid = { x: (rect[0] + rect[2]) / 2, y: (rect[1] + rect[3]) / 2 };
  return blocks.filter((b) => inside(mid, b.box)).slice(0, 1);
}

interface PageLit { lit: (Lit & { rects: Rect[]; i: number })[]; uses: Use[]; hits: { rects: Rect[]; i: number }[] }
const NOTHING: PageLit = { lit: [], uses: [], hits: [] };
interface PageHandlers {
  select: (s: Selection | null) => void; menu: (s: Selection, at: Point) => void; area: (page: number, rect: Rect) => void; openUse: (u: Use) => void;
}

/** Memoised, because a long document has many of these and most changes touch one or none. */
const PageView = memo(function PageView({ docId, count, page, zoom, marks, active, nonce, hit, area, sel, chosen, strength, spotlight, on }: {
  docId: string; count: number; page: DocDetail["pages"][0]; zoom: number; marks: PageLit; active: number; nonce: number; hit: number;
  area: boolean; sel: Selection | null; chosen: Rect | null; strength: number; spotlight: boolean; on: React.MutableRefObject<PageHandlers>;
}) {
  const ref = useRef<HTMLElement>(null);
  const [near, setNear] = useState(false);
  const [width, setWidth] = useState(0);
  const [data, setData] = useState<PageData | null>(null);
  const [drawn, setDrawn] = useState(false);
  const [drag, setDrag] = useState<{ from: Point; to: Point } | null>(null);
  const [over, setOver] = useState<Use[]>([]);
  const start = useRef<number | null>(null);
  const moved = useRef(false);
  const n = page.number;

  useEffect(() => {
    const o = new IntersectionObserver(([e]) => setNear(e.isIntersecting), { rootMargin: "1200px 0px" });
    o.observe(ref.current!);
    return () => o.disconnect();
  }, []);
  useLayoutEffect(() => {
    // Only ever ask for a larger picture, so zooming out doesn't load a page again.
    if (near && ref.current) setWidth((w) => Math.max(w, ref.current!.clientWidth * Math.min(2, window.devicePixelRatio || 1)));
  }, [near, zoom]);
  useEffect(() => {
    if (near && !data && !page.error) api.words(docId, n).then(setData).catch(() => {});
  }, [near, data, docId, n, page.error]);
  useEffect(() => { if (!area) setDrag(null); }, [area]);

  const lines = data?.lines ?? [];
  const words = useMemo(() => (data?.lines ?? []).flat(), [data]);
  const at = (e: PointerEvent | React.MouseEvent): Point => {
    const r = ref.current!.getBoundingClientRect();
    return { x: Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), y: Math.min(1, Math.max(0, (e.clientY - r.top) / r.height)) };
  };
  const wordAt = (p: Point, loose = false): number => {
    const i = words.findIndex((w) => inside(p, w.slice(2, 6) as Rect, 0.002));
    if (i >= 0 || !loose) return i;
    const line = lines.filter((l) => l.length).reduce<{ d: number; l: Word[] } | null>((b, l) => {
      const d = Math.abs(p.y - (l[0][3] + l[0][5]) / 2) + (p.x < l[0][2] - 0.1 || p.x > l[l.length - 1][4] + 0.1 ? 0.05 : 0);
      return !b || d < b.d ? { d, l } : b;
    }, null);
    const w = line?.l.reduce((b, c) => (Math.abs(p.x - (c[2] + c[4]) / 2) < Math.abs(p.x - (b[2] + b[4]) / 2) ? c : b));
    return w ? words.indexOf(w) : -1;
  };
  const span = (i: number, j: number): Selection => {
    const part = words.slice(Math.min(i, j), Math.max(i, j) + 1);
    return { document: docId, start: part[0][0], end: part[part.length - 1][1], text: part.map((w) => w[6]).join(" ") };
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
    if (area) {
      // Without this the browser starts its own text selection or scroll and takes the pointer away.
      e.preventDefault();
      window.getSelection()?.removeAllRanges();
      ref.current!.setPointerCapture(e.pointerId);
      return setDrag({ from: p, to: p });
    }
    if (e.pointerType === "touch") return;
    const i = wordAt(p);
    start.current = i >= 0 ? i : null;
    if (i >= 0) { e.preventDefault(); ref.current!.setPointerCapture(e.pointerId); }
  };
  const move = (e: PointerEvent) => {
    if (drag) return setDrag({ ...drag, to: at(e) });
    if (area) return;
    if (start.current !== null) {
      const j = wordAt(at(e), true);
      if (j >= 0 && j !== start.current) {
        moved.current = true;
        on.current.select(span(start.current, j));
      }
      return;
    }
    if (marks.uses.length) {
      const p = at(e);
      const here = marks.uses.filter((u) => u.quote.boxes.some((b) => b.page === n && b.rects.some((r) => inside(p, r, 0.003))));
      if (here.length !== over.length || here.some((u, k) => u !== over[k])) {
        setOver(here);
        const a = here.find((u) => u.kind === "answer");
        setHover(a ? { answer: a.id, point: a.point! } : null);
      }
    }
  };
  const up = (e: PointerEvent) => {
    if (e.button !== 0) return;
    if (drag) {
      const rect = between(drag.from, at(e));
      setDrag(null);
      const small = rect[2] - rect[0] < 0.012 && rect[3] - rect[1] < 0.01;
      const under = (data?.blocks ?? []).filter((b) => inside(drag.from, b.box)).sort((a, b) => size(a.box) - size(b.box))[0];
      if (small && !under) return;
      on.current.area(n, small ? under.box : rect);
      return;
    }
    if (area) return;
    if (!moved.current) {
      const i = wordAt(at(e));
      on.current.select(i >= 0 ? sentence(i) : null);
    }
    start.current = null;
    moved.current = false;
  };
  const menu = (e: React.MouseEvent) => {
    const i = wordAt(at(e), true);
    if (i < 0 || area) return;
    e.preventDefault();
    const within = sel && words[i][0] >= sel.start && words[i][1] <= sel.end;
    on.current.menu(within ? sel : sentence(i), { x: e.clientX, y: e.clientY });
  };

  const focus = marks.lit.find((l) => l.i === active);
  // Two labels on neighbouring lines would cover each other, so the first one speaks for both.
  const labelled = marks.lit.filter((l, i, all) => l.i === active || !all.some((o, j) => (j < i || o.i === active) && o !== l && Math.abs(o.rects[0][1] - l.rects[0][1]) < 0.035 && Math.abs(o.rects[0][0] - l.rects[0][0]) < 0.45));
  const selected = sel ? words.filter((w) => w[0] < sel.end && w[1] > sel.start) : [];
  const box = drag && between(drag.from, drag.to);
  const taking = box && size(box) > 0.0002 ? pick(data?.blocks ?? [], box) : [];
  return (
    <figure ref={ref} data-page={n} className="page" data-area={area} data-dragging={Boolean(drag)} style={{ width: `${zoom * 100}%`, aspectRatio: `${page.width} / ${page.height}` }}
      onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={() => { setDrag(null); start.current = null; }}
      onPointerLeave={() => { if (over.length) setOver([]); setHover(null); }} onContextMenu={menu}>
      {near && !page.error && !drawn && <img className="rough" src={api.image(docId, n, 1100)} alt="" draggable={false} />}
      {near && !page.error && width > 0 && <img src={api.image(docId, n, width)} alt={`Page ${n} of ${count}`} draggable={false} decoding="async" onLoad={() => setDrawn(true)} />}
      {page.error && <p className="page-error">{page.error}</p>}
      {near && marks.uses.flatMap((u, i) => u.quote.boxes.filter((b) => b.page === n).flatMap((b) => b.rects.map((r, j) => (
        <span key={`u${i}-${j}`} className="used" data-kind={u.kind} style={place(r)} />))))}
      {marks.hits.flatMap((h) => h.rects.map((r, j) => <span key={`h${h.i}-${j}`} className="lit" data-mark="hit" data-active={h.i === hit} style={place(r)} />))}
      {focus?.quote.cell?.page === n && focus.quote.cell.labels.map((r, i) => <span key={`c${i}`} className="cell-label" style={place(r, 0)} />)}
      {focus?.quote.cell?.page === n && <span className="cell-box" style={place(focus.quote.cell.box, 0)} />}
      {marks.lit.map((l) => (
        <Fragment key={`${nonce}-${l.i}`}>
          {l.rects.map((r, j) => (
            <span key={j} className="lit" data-mark={l.mark} data-active={l.i === active} style={{ ...place(r), opacity: strength, animationDelay: `${j * 60}ms` }} />
          ))}
          {l.label && labelled.includes(l) && <em className="lit-label" data-mark={l.mark} data-room={l.rects[0][0] > 0.3} style={{ left: `${l.rects[0][0] * 100}%`, top: `${(l.rects[0][0] > 0.3 ? l.rects[0][1] : l.rects[l.rects.length - 1][3]) * 100}%` }}>{l.label}</em>}
        </Fragment>
      ))}
      {selected.map((w) => <span key={w[0]} className="picked" style={place(w.slice(2, 6) as Rect, 0.15)} />)}
      {area && near && data?.blocks.map((b, i) => (
        <span key={i} className="block" data-type={b.type} data-on={taking.includes(b)} style={place(b.box, 0.5)}>
          <em>{NAMES[b.type]}{b.type === "table" && ` ${b.rows} × ${b.cols}`}</em>
        </span>
      ))}
      {chosen && <span className="chosen" style={place(chosen, 0.5)} />}
      {box && <span className="drawn" style={place(box, 0)} />}
      {spotlight && focus && (
        <svg className="spot" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden>
          <path fillRule="evenodd" d={`M0 0H100V100H0Z ${focus.rects.map(([a, b, c, d]) => `M${a * 100 - 1} ${b * 100 - 0.5}H${c * 100 + 1}V${d * 100 + 0.5}H${a * 100 - 1}Z`).join(" ")}`} />
        </svg>
      )}
      {over.length > 0 && !sel && (
        <div className="used-tip" style={{ top: `${(over[0].quote.boxes.find((b) => b.page === n)?.rects[0][3] ?? 0) * 100}%` }}>
          {[...new Map(over.map((u) => [u.id, u])).values()].slice(0, 3).map((u) => (
            <button key={u.id} onPointerDown={(e) => e.stopPropagation()} onPointerUp={(e) => e.stopPropagation()} onClick={() => on.current.openUse(u)}>
              <b>{u.kind === "finding" ? "Finding" : "Answer"}</b> {u.label}
            </button>
          ))}
        </div>
      )}
      <figcaption>{n}{page.ocr && " (scanned)"}</figcaption>
    </figure>
  );
});
const NAMES: Record<BlockType, string> = { heading: "Heading", paragraph: "Paragraph", list: "List item", table: "Table", figure: "Figure" };
const size = ([x0, y0, x1, y1]: Rect) => (x1 - x0) * (y1 - y0);

/** Everything to draw, sorted by page once, so a page renders again only when its own marks change. */
function usePageMarks(lit: Lit[], uses: Use[], hits: Quote[] | null): (page: number) => PageLit {
  return useMemo(() => {
    const out = new Map<number, PageLit>();
    const on = (n: number) => out.get(n) ?? out.set(n, { lit: [], uses: [], hits: [] }).get(n)!;
    lit.forEach((l, i) => l.quote.boxes.forEach((b) => on(b.page).lit.push({ ...l, rects: b.rects, i })));
    uses.forEach((u) => new Set(u.quote.boxes.map((b) => b.page)).forEach((n) => on(n).uses.push(u)));
    hits?.forEach((q, i) => q.boxes.forEach((b) => on(b.page).hits.push({ rects: b.rects, i })));
    return (n: number) => out.get(n) ?? NOTHING;
  }, [lit, uses, hits]);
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
