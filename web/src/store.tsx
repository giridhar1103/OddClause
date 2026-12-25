import { createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { type Answer, api, type Doc, type Finding, type Info, type Quote, type Rect, type Space, type Stance } from "./api";

/** What a highlight means. Each kind has its own colour and its own line style. */
export type Mark = "active" | "related" | Stance | "hit";
export interface Lit { quote: Quote; mark: Mark; label?: string }
export interface Pane { doc: string; lit: Lit[]; active: number; page?: number; nonce: number }
export interface Selection { document: string; start: number; end: number; text: string }
export interface Task {
  kind: "disagree" | "region"; title: string; text: string; origin?: { document: string; start: number; end: number };
  region?: { document: string; page: number; rect: Rect };
}
/** A place where a part of a document is already used, for reading citations backwards. */
export interface Use { quote: Quote; kind: "answer" | "finding"; id: string; label: string; point?: number }

interface Store {
  space: Space;
  info: Info | null;
  refresh: () => Promise<void>;
  patch: (f: (s: Space) => Space) => void;
  doc: (id: string) => Doc | undefined;
  finding: (id: string) => Finding | undefined;
  panes: Pane[];
  tabs: string[];
  open: (lit: Lit[], active?: number) => void;
  openDoc: (id: string, page?: number, pane?: number) => void;
  openBoth: (a: Pane, b: Pane) => void;
  closeTab: (id: string) => void;
  single: () => void;
  split: (id: string) => void;
  view: string;
  go: (view: string, id?: string) => void;
  item: string;
  task: Task | null;
  setTask: (t: Task | null) => void;
  uses: Use[];
  recount: () => void;
  prefs: Prefs;
  setPrefs: (p: Partial<Prefs>) => void;
  say: (text: string) => void;
  mobilePages: boolean;
  setMobilePages: (v: boolean) => void;
}
export interface Prefs { spotlight: boolean; strength: number; dark: boolean; support: boolean; sync: boolean; panel: number }

// Pointing at a page changes this many times a second, so it lives outside React's tree and only the
// answer being pointed at renders again.
type Hover = { answer: string; point: number } | null;
let hover: Hover = null;
const listeners = new Set<() => void>();
export function setHover(h: Hover) {
  if (h?.answer === hover?.answer && h?.point === hover?.point) return;
  hover = h;
  listeners.forEach((f) => f());
}
const listen = (f: () => void) => { listeners.add(f); return () => { listeners.delete(f); }; };
export const useHovered = (answer: string) => useSyncExternalStore(listen, () => (hover?.answer === answer ? hover.point : -1));

const Ctx = createContext<Store | null>(null);
export const useStore = () => useContext(Ctx)!;

const DEFAULTS: Prefs = {
  spotlight: false, strength: 1, support: false, sync: false, panel: 440,
  dark: window.matchMedia("(prefers-color-scheme: dark)").matches,
};

export function readPrefs(): Prefs {
  try {
    return { ...DEFAULTS, ...JSON.parse(localStorage.getItem("oddclause") ?? "{}") };
  } catch {
    return DEFAULTS;
  }
}

export function Provider({ id, view, item, children }: { id: string; view: string; item: string; children: (s: Space | null, error: string) => ReactNode }) {
  const [space, setSpace] = useState<Space | null>(null);
  const [info, setInfo] = useState<Info | null>(null);
  const [error, setError] = useState("");
  const [panes, setPanes] = useState<Pane[]>([]);
  const [tabs, setTabs] = useState<string[]>([]);
  const [task, setTask] = useState<Task | null>(null);
  const [prefs, setPrefsState] = useState(readPrefs);
  const [toast, setToast] = useState("");
  const [mobilePages, setMobilePages] = useState(false);
  const nonce = useRef(1);

  const refresh = useCallback(async () => {
    try {
      setSpace(await api.space(id));
      setError("");
    } catch (e) {
      setError((e as Error).message);
    }
  }, [id]);
  const recount = useCallback(() => { api.info().then(setInfo).catch(() => {}); }, []);
  useEffect(() => {
    refresh();
    recount();
  }, [refresh, recount]);
  // Work in progress is polled through a small status call. The whole set is fetched again only when a
  // document or finding has arrived. A finished set is left alone.
  const busy = Boolean(space?.busy);
  const latest = useRef(space);
  latest.current = space;
  useEffect(() => {
    if (!busy) return;
    let timer = 0;
    let gone = false;
    const look = async () => {
      try {
        const p = await api.progress(id);
        if (gone) return;
        const now = latest.current!;
        const ready = (ds: { status?: string }[]) => ds.filter((d) => d.status === "ready" || d.status === "failed").length;
        if (!p.busy || p.findings !== now.findings.length || ready(p.documents) !== ready(now.documents) || p.documents.length !== now.documents.length) await refresh();
        else setSpace((s) => s && { ...s, busy: p.busy, queue: p.queue, analysis: p.analysis, analysis_note: p.analysis_note, pipeline: p.pipeline,
          documents: s.documents.map((d) => ({ ...d, ...p.documents.find((x) => x.id === d.id) })) });
        setInfo((i) => i && { ...i, allowance: p.allowance });
      } catch { /* the next look may work */ }
      if (!gone) timer = window.setTimeout(look, 900);
    };
    timer = window.setTimeout(look, 350);
    return () => { gone = true; window.clearTimeout(timer); };
  }, [busy, id, refresh]);
  useEffect(() => {
    const root = document.documentElement;
    const theme = prefs.dark ? "dark" : "light";
    // A theme switch cross-fades where the browser can, and snaps where it can't or motion is reduced.
    const fade = root.dataset.theme && root.dataset.theme !== theme && "startViewTransition" in document && !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (fade) (document as Document & { startViewTransition: (f: () => void) => unknown }).startViewTransition(() => { root.dataset.theme = theme; });
    else root.dataset.theme = theme;
    localStorage.setItem("oddclause", JSON.stringify(prefs));
  }, [prefs]);
  useEffect(() => {
    if (!toast) return;
    const t = window.setTimeout(() => setToast(""), 3200);
    return () => window.clearTimeout(t);
  }, [toast]);

  const remember = (...ids: string[]) => setTabs((t) => [...t, ...ids.filter((i) => !t.includes(i))].slice(-6));
  const open = useCallback((lit: Lit[], active = 0) => {
    const target = lit[active]?.quote;
    if (!target) return;
    setMobilePages(true);
    remember(target.document);
    setPanes((p) => {
      const next: Pane = {
        doc: target.document, lit: lit.filter((l) => l.quote.document === target.document),
        active: lit.filter((l) => l.quote.document === target.document).indexOf(lit[active]), nonce: nonce.current++,
      };
      // Evidence opens where its document already is, so a comparison stays in place.
      const at = p.length === 2 && p[1].doc === target.document ? 1 : 0;
      return p.length ? p.map((x, i) => (i === at ? next : x)) : [next];
    });
  }, []);
  const openDoc = useCallback((doc: string, page?: number, pane = 0) => {
    remember(doc);
    setPanes((p) => {
      const next: Pane = { doc, lit: [], active: -1, page, nonce: nonce.current++ };
      return p.length ? p.map((x, i) => (i === pane ? next : x)) : [next];
    });
  }, []);
  const openBoth = useCallback((a: Pane, b: Pane) => {
    remember(a.doc, b.doc);
    setPanes([{ ...a, nonce: nonce.current++ }, { ...b, nonce: nonce.current++ }]);
  }, []);
  const split = useCallback((doc: string) => {
    setPanes((p) => [p[0] ?? { doc, lit: [], active: -1, nonce: nonce.current++ }, { doc, lit: [], active: -1, nonce: nonce.current++ }]);
  }, []);
  const single = useCallback(() => setPanes((p) => p.slice(0, 1)), []);
  const closeTab = useCallback((doc: string) => {
    setTabs((t) => {
      const rest = t.filter((x) => x !== doc);
      setPanes((p) => {
        const left = p.filter((x) => x.doc !== doc);
        return left.length ? left : rest.length ? [{ doc: rest[rest.length - 1], lit: [], active: -1, nonce: nonce.current++ }] : [];
      });
      return rest;
    });
  }, []);

  // Open the first document once there is something to show.
  const first = space?.documents.find((d) => d.status === "ready")?.id;
  useEffect(() => {
    if (first && !panes.length) openDoc(first);
  }, [first, panes.length, openDoc]);

  const uses = useMemo<Use[]>(() => {
    if (!space) return [];
    return [
      ...space.findings.flatMap((f) =>
        f.sources.filter((q) => q.stance !== "context").map((q) => ({ quote: q, kind: "finding" as const, id: f.id, label: f.title }))),
      ...space.answers.flatMap((a) =>
        a.points.flatMap((p, i) => p.quotes.map((q) => ({ quote: q, kind: "answer" as const, id: a.id, label: a.question, point: i })))),
    ];
  }, [space]);

  const value: Store | null = space && {
    space, info, refresh, panes, tabs, open, openDoc, openBoth, closeTab, single, split, view, item, task, setTask, uses, recount,
    prefs, mobilePages, setMobilePages,
    patch: (f) => setSpace((s) => s && f(s)),
    doc: (d) => space.documents.find((x) => x.id === d),
    finding: (f) => space.findings.find((x) => x.id === f),
    go: (v, i) => {
      window.location.hash = `#/s/${id}/${v}${i ? `/${i}` : ""}`;
      setMobilePages(false);
    },
    setPrefs: (p) => setPrefsState((x) => ({ ...x, ...p })),
    say: setToast,
  };
  return (
    <Ctx.Provider value={value}>
      {children(space, error)}
      <div className="toast" role="status" data-on={Boolean(toast)}>{toast}</div>
    </Ctx.Provider>
  );
}

/** Colour a finding's source by the part it plays. */
export function litFinding(f: Finding): Lit[] {
  return f.sources.map((s) => ({
    quote: s, label: s.side,
    mark: f.verification === "uncertain" && s.stance === "conflicting" ? "related" : s.stance,
  }));
}
export const litAnswer = (a: Answer, point: number): Lit[] =>
  a.points[point].quotes.map((q) => ({ quote: q, mark: "active" as const }));
export const plain = (quotes: Quote[]): Lit[] => quotes.map((q) => ({ quote: q, mark: "active" as const }));
