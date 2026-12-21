import { Activity, Clock, FileText, FolderOpen, GitCompareArrows, Library as Lib, MessageSquare, Moon, Search, ShieldCheck, Sun } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { AreaPanel } from "./Area";
import { Ask } from "./Ask";
import { Investigate } from "./Investigate";
import { Library, TaskPanel, Timeline, Verify } from "./Panels";
import { Meter } from "./Meter";
import { Run, RunReport } from "./Run";
import { Logo } from "./Shell";
import { Provider, useStore } from "./store";
import { Viewers } from "./Viewer";

const VIEWS = [
  { key: "investigate", name: "Investigate", icon: GitCompareArrows, group: "Review" }, { key: "ask", name: "Ask", icon: MessageSquare, group: "Review" },
  { key: "verify", name: "Fact check", icon: ShieldCheck, group: "Review" }, { key: "timeline", name: "Timeline", icon: Clock, group: "This set" },
  { key: "library", name: "Documents", icon: Lib, group: "This set" }, { key: "pipeline", name: "Pipeline", icon: Activity, group: "This set" },
];

export function SpaceApp({ id, view, item }: { id: string; view: string; item: string }) {
  return (
    <Provider id={id} view={view} item={item}>
      {(space, error) => space ? <Layout /> : <main className="notice">{error ? <><h1>This set can't be opened</h1><p>{error}</p><a className="button" href="#/">Back to the start</a></> : <p className="opening" aria-live="polite"><i aria-hidden />Opening the set</p>}</main>}
    </Provider>
  );
}

function Layout() {
  const s = useStore();
  const [palette, setPalette] = useState(false);
  const [watching, setWatching] = useState(true);
  const many = s.space.documents.length > 1;
  const view = s.view || (many ? "investigate" : "ask");
  // The run is shown while it happens, until the reader opens a page or a finding.
  const opened = s.panes.some((p) => p.lit.length);
  useEffect(() => { if (opened || s.task) setWatching(false); }, [opened, s.task]);
  useEffect(() => { if (!s.space.busy) setWatching(true); }, [s.space.busy]);
  const running = s.space.busy > 0 && watching && !opened;
  const openCount = s.space.findings.filter((f) => f.review === "open").length;
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setPalette(true); }
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);
  const resize = (e: React.PointerEvent) => {
    e.preventDefault();
    const from = e.clientX;
    const frame = (e.currentTarget as HTMLElement).closest<HTMLElement>(".app")!;
    let width = s.prefs.panel;
    // The width is written straight to the page while dragging, and saved once at the end.
    const move = (m: PointerEvent) => {
      width = Math.min(Math.max(340, s.prefs.panel + m.clientX - from), window.innerWidth * 0.6);
      frame.style.setProperty("--panel", `${width}px`);
    };
    const up = () => { window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up); s.setPrefs({ panel: width }); };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };
  return (
    <div className="app" data-pages={s.mobilePages} style={{ ["--panel" as string]: `${s.prefs.panel}px` }}>
      <header className="bar">
        <Logo />
        <a className="crumb" href="#/" title="All sets"><FolderOpen size={15} /><span>{s.space.name}</span></a>
        <button className="jump" onClick={() => setPalette(true)}><Search size={14} /><span>Go to anything</span><kbd>Ctrl K</kbd></button>
        <Meter a={s.info?.allowance} />
        <button className="icon" onClick={() => s.setPrefs({ dark: !s.prefs.dark })} aria-label={s.prefs.dark ? "Use light colours" : "Use dark colours"}>{s.prefs.dark ? <Sun size={17} /> : <Moon size={17} />}</button>
        <div className="switch phone-only" role="group" aria-label="View"><button aria-pressed={!s.mobilePages} onClick={() => s.setMobilePages(false)}>Panel</button><button aria-pressed={s.mobilePages} onClick={() => s.setMobilePages(true)}>Pages</button></div>
      </header>
      <nav className="rail" aria-label="Workspaces">
        {["Review", "This set"].map((g) => (
          <div key={g} className="rail-group" role="group" aria-label={g}>
            <h4>{g}</h4>
            {VIEWS.filter((v) => v.group === g && (many || v.key !== "timeline")).map((v) => (
              <button key={v.key} aria-current={view === v.key && !s.task} title={v.name} onClick={() => { s.setTask(null); s.go(v.key); }}>
                <v.icon size={17} /><span>{v.name}</span>{v.key === "investigate" && openCount > 0 && <b aria-label={`${openCount} open`}>{openCount}</b>}
              </button>
            ))}
          </div>
        ))}
        <a className="rail-foot" href={`./api/workspaces/${s.space.id}/report.html`} target="_blank" rel="noreferrer" title="Open the report, ready to print"><FileText size={16} /><span>Report</span></a>
      </nav>
      <aside className="panel">
        {s.task ? s.task.kind === "region" ? <AreaPanel task={s.task} /> : <TaskPanel task={s.task} /> : view === "ask" ? <Ask /> : view === "verify" ? <Verify /> : view === "timeline" ? <Timeline /> : view === "library" ? <Library /> : view === "pipeline" ? <RunReport /> : <Investigate />}
      </aside>
      <div className="splitter" onPointerDown={resize} role="separator" aria-orientation="vertical" aria-label="Resize the panel" />
      {running ? <Run onClose={() => setWatching(false)} /> : <Viewers />}
      {palette && <Palette onClose={() => setPalette(false)} />}
    </div>
  );
}

function Palette({ onClose }: { onClose: () => void }) {
  const s = useStore();
  const ref = useRef<HTMLDialogElement>(null);
  const [q, setQ] = useState("");
  const [at, setAt] = useState(0);
  useEffect(() => { ref.current?.showModal(); }, []);
  const all: { label: string; kind: string; run: () => void }[] = [
    ...VIEWS.map((v) => ({ label: v.name, kind: "Go to", run: () => { s.setTask(null); s.go(v.key); } })),
    ...s.space.documents.filter((d) => d.status === "ready").map((d) => ({ label: d.filename, kind: "Document", run: () => s.openDoc(d.id) })),
    ...s.space.findings.map((f) => ({ label: f.title, kind: "Finding", run: () => { s.setTask(null); s.go("investigate", f.id); } })),
    ...s.space.answers.map((a) => ({ label: a.question, kind: "Answer", run: () => { s.setTask(null); s.go("ask", a.id); } })),
    { label: s.prefs.spotlight ? "Turn spotlight off" : "Spotlight the evidence", kind: "View", run: () => s.setPrefs({ spotlight: !s.prefs.spotlight }) },
    { label: s.prefs.dark ? "Light colours" : "Dark colours", kind: "View", run: () => s.setPrefs({ dark: !s.prefs.dark }) },
    ...[0.4, 0.7, 1].map((n) => ({ label: `Highlights at ${n * 100}%`, kind: "View", run: () => s.setPrefs({ strength: n }) })),
    { label: "Open the report", kind: "Export", run: () => window.open(`./api/workspaces/${s.space.id}/report.html`, "_blank", "noopener") },
  ];
  const words = q.toLowerCase().split(/\s+/).filter(Boolean);
  const shown = all.filter((x) => words.every((w) => `${x.kind} ${x.label}`.toLowerCase().includes(w))).slice(0, 12);
  const pick = (i: number) => { if (shown[i]) { shown[i].run(); ref.current?.close(); } };
  return (
    <dialog className="palette" ref={ref} onClose={onClose} onClick={(e) => e.target === ref.current && ref.current?.close()} aria-label="Go to anything">
      <input autoFocus value={q} onChange={(e) => { setQ(e.target.value); setAt(0); }} placeholder="Documents, findings, answers, actions" aria-label="Search"
        onKeyDown={(e) => { if (e.key === "ArrowDown") { e.preventDefault(); setAt(Math.min(at + 1, shown.length - 1)); } if (e.key === "ArrowUp") { e.preventDefault(); setAt(Math.max(0, at - 1)); } if (e.key === "Enter") pick(at); }} />
      <ul>{shown.map((x, i) => <li key={i}><button data-on={i === at} onMouseEnter={() => setAt(i)} onClick={() => pick(i)}><small>{x.kind}</small>{x.label}</button></li>)}</ul>
      {!shown.length && <p>Nothing matches.</p>}
    </dialog>
  );
}
