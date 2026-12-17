import { ArrowLeft, FileText, Plus, ShieldCheck, Trash2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api, type Checked, type Probe, type Term, type TimelineData } from "./api";
import { Cites } from "./Ask";
import { plain, type Task, useStore } from "./store";
import { send } from "./upload";
import { useDoc } from "./Viewer";

// -- what disagrees with this ----------------------------------------------------------------------------

const GROUPS: [Probe["items"][0]["relation"], string, "conflicting" | "superseded" | "supporting" | "context"][] = [
  ["disagrees", "Disagrees", "conflicting"], ["changes", "Changes it, or is changed by it", "superseded"], ["agrees", "Says the same", "supporting"],
  ["different scope", "Similar, but about something else", "context"],
];
export function TaskPanel({ task }: { task: Task }) {
  const s = useStore();
  const [r, setR] = useState<Probe | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let gone = false;
    setR(null);
    setError("");
    api.disagree(s.space.id, task.text, task.origin).then((x) => { if (!gone) setR(x); s.recount(); }).catch((e: Error) => !gone && setError(e.message));
    return () => { gone = true; };
  }, [task, s.space.id]);
  const dated = r?.items.filter((i) => i.dated && i.relation !== "different scope").sort((a, b) => a.dated.localeCompare(b.dated));
  return (
    <div className="scroll">
      <header className="panel-head"><button className="back" onClick={() => s.setTask(null)}><ArrowLeft size={16} />Back</button></header>
      <h2>{task.title}</h2>
      <blockquote>{task.text.slice(0, 420)}{task.text.length > 420 && "..."}</blockquote>
      {error && <p className="error" role="alert">{error}</p>}
      {!r && !error && <p className="working" aria-live="polite">Reading what the other documents say about this</p>}
      {r && (
        <>
          <p>{r.summary}</p>
          {GROUPS.map(([k, name, mark]) => {
            const items = r.items.filter((i) => i.relation === k);
            return items.length > 0 && (
              <section key={k} className="probe"><h3 data-mark={mark}>{name}<b>{items.length}</b></h3>
                <ul className="sources">{items.map((q, i) => (
                  <li key={i} data-mark={mark}><button onClick={() => s.open(items.map((x) => ({ quote: x, mark })), i)}><span><mark data-mark={mark}>{q.text ?? ""}</mark>{q.why}</span><small>{q.title}, page {q.page}{q.dated && `, dated ${q.dated}`}</small></button></li>
                ))}</ul></section>
            );
          })}
          {!r.items.length && <p>None of the {r.read} closest passages speaks to the same matter.</p>}
          {dated && dated.length > 1 && <p className="small">Earliest source here: {dated[0].title}, {dated[0].dated}.</p>}
        </>
      )}
    </div>
  );
}

// -- check any text --------------------------------------------------------------------------------------

const VERDICT: Record<string, string> = { supported: "Supported", "partly supported": "Partly right", contradicted: "Contradicted", unknown: "Not covered" };
export function Verify() {
  const s = useStore();
  const [text, setText] = useState("");
  const [r, setR] = useState<Checked | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const run = async (t: string) => {
    if (t.trim().length < 8 || busy) return;
    setBusy(true);
    setError("");
    setR(null);
    try { setR(await api.verify(s.space.id, t)); s.recount(); } catch (e) { setError((e as Error).message); }
    setBusy(false);
  };
  useEffect(() => {
    const check = (e: Event) => { const t = (e as CustomEvent<string>).detail; setText(t); run(t); };
    window.addEventListener("check", check);
    return () => window.removeEventListener("check", check);
  });
  return (
    <div className="scroll">
      <header className="panel-head"><h2>Fact check</h2></header>
      <p>Paste an email, a summary or anything else. Each sentence is checked against the documents.</p>
      <textarea className="paste" rows={6} value={text} onChange={(e) => setText(e.target.value)} maxLength={4000} aria-label="Text to check" placeholder="Our agreement lasts two years, and invoices are due after 30 days." />
      <button className="button" disabled={busy || text.trim().length < 8} onClick={() => run(text)}><ShieldCheck size={16} />{busy ? "Checking" : "Check it"}</button>
      {error && <p className="error" role="alert">{error}</p>}
      {busy && <p className="working" aria-live="polite">Comparing each sentence with the documents</p>}
      {r && <ul className="verdicts" aria-live="polite">{r.statements.map((x, i) => (
        <li key={i} data-verdict={x.verdict}><em>{VERDICT[x.verdict]}</em><p>{x.text}</p><p className="small">{x.why} <Cites quotes={x.quotes} open={(n) => s.open(plain(x.quotes), n)} /></p>{x.better && <p className="better"><b>The documents say:</b> {x.better}</p>}</li>
      ))}</ul>}
    </div>
  );
}

// -- over time ---------------------------------------------------------------------------------------------

export function Timeline() {
  const s = useStore();
  const [t, setT] = useState<TimelineData | null>(null);
  useEffect(() => { api.timeline(s.space.id).then(setT).catch(() => {}); }, [s.space.id, s.space.findings]);
  if (!t) return <div className="scroll"><p className="working">Putting the documents in order</p></div>;
  return (
    <div className="scroll">
      <header className="panel-head"><h2>Timeline</h2></header>
      <ol className="dates big">{t.documents.map((d) => (
        <li key={d.id}><button onClick={() => s.openDoc(d.id, 1)}><time>{d.effective_from ?? d.dated ?? "No date"}</time><b>{d.title}</b><small>{[d.kind, d.state === "draft" && "draft", d.changes && `changes ${d.changes}`, d.effective_until && `until ${d.effective_until}`].filter(Boolean).join(", ")}</small></button></li>
      ))}</ol>
      {t.tracks.length > 0 && <><h3>How disputed points moved</h3><ul className="tracks">{t.tracks.map((k) => (
        <li key={k.id}><button className="link" onClick={() => s.go("investigate", k.id)}>{k.title}</button>
          <div>{k.steps.map((x, i) => <span key={i} data-mark={x.stance} title={x.title}><small>{x.from ?? "no date"}</small>{x.side}</span>)}</div></li>
      ))}</ul></>}
    </div>
  );
}

// -- documents ---------------------------------------------------------------------------------------------

export function Library() {
  const s = useStore();
  const input = useRef<HTMLInputElement>(null);
  const [error, setError] = useState("");
  const [open, setOpen] = useState("");
  const [names, setNames] = useState(false);
  const add = async (files: FileList | File[]) => {
    setError("");
    await send(s.space.id, [...files], s.info, s.refresh, s.space.documents.length).catch((e: Error) => setError(e.message));
    s.refresh();
    s.recount();
  };
  const remove = async (id: string, name: string) => {
    if (!window.confirm(`Delete ${name}? Findings and answers that rely on it go too.`)) return;
    await api.removeDoc(id).catch((e: Error) => setError(e.message));
    s.closeTab(id);
    s.refresh();
  };
  return (
    <div className="scroll" onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); if (s.space.mine) add(e.dataTransfer.files); }}>
      <header className="panel-head"><h2>Documents</h2>
        {s.space.mine && <button className="button" onClick={() => input.current?.click()}><Plus size={16} />Add PDFs</button>}
        <input ref={input} type="file" accept="application/pdf,.pdf" multiple hidden onChange={(e) => { if (e.target.files) add(e.target.files); e.target.value = ""; }} />
      </header>
      {s.space.note && <p>{s.space.note}</p>}
      {!s.space.mine && <p className="small">This is a shared sample. <button className="link" onClick={async () => { const { id } = await api.copy(s.space.id); window.location.hash = `#/s/${id}/library`; }}>Make your own copy</button> to add documents to it.</p>}
      {error && <p className="error" role="alert">{error}</p>}
      <ul className="docs">
        {s.space.documents.map((d) => (
          <li key={d.id}>
            <div className="doc-row">
              <button onClick={() => { setOpen(open === d.id ? "" : d.id); if (d.status === "ready") s.openDoc(d.id); }} aria-expanded={open === d.id}>
                <FileText size={18} />
                <span><strong>{d.filename}</strong><small>
                  {d.status === "failed" ? <span className="error">{d.error}</span> : d.status !== "ready" ? d.stage
                    : [d.kind, d.dated, `${d.page_count} ${d.page_count === 1 ? "page" : "pages"}`, d.ocr_pages > 0 && `${d.ocr_pages} scanned`, d.facts_status === "ready" ? `${d.claims} statements read` : d.facts_status === "failed" ? "statements could not be read" : "reading its statements"].filter(Boolean).join(", ")}
                </small>{["queued", "working"].includes(d.status) && <i className="bar-line"><i style={{ width: `${Math.max(4, d.progress * 100)}%` }} /></i>}</span>
              </button>
              {s.space.mine && <button className="icon" onClick={() => remove(d.id, d.filename)} aria-label={`Delete ${d.filename}`}><Trash2 size={16} /></button>}
            </div>
            {open === d.id && d.status === "ready" && (
              <div className="doc-more">
                {d.profile.changes && <p className="small">Changes: {d.profile.changes}</p>}
                {d.profile.precedence && <p className="small">On which document prevails: "{d.profile.precedence}"</p>}
                {s.space.mine && s.space.documents.length > 1 && <label className="check"><input type="checkbox" checked={d.authoritative} onChange={(e) => api.authority(d.id, e.target.checked).then(s.refresh)} />I treat this one as authoritative</label>}
                <Terms id={d.id} />
              </div>
            )}
          </li>
        ))}
      </ul>
      {!s.space.documents.length && <p className="nothing">Drop PDFs here: an agreement with its amendments, orders and invoices works best.</p>}
      {s.space.documents.length > 1 && <button className="toggle" aria-expanded={names} onClick={() => setNames(!names)}>People and companies</button>}
      {names && <Names />}
    </div>
  );
}

function Terms({ id }: { id: string }) {
  const s = useStore();
  const [n, setN] = useState(0);
  const doc = useDoc(id, `terms${n}`);
  const [last, setLast] = useState(doc);
  useEffect(() => { if (doc) setLast(doc); }, [doc]);
  const wait = !last || last.terms_status === "working";
  useEffect(() => {
    if (!wait) return;
    const t = window.setTimeout(() => setN((x) => x + 1), 2500);
    return () => window.clearTimeout(t);
  }, [wait, n]);
  if (wait) return <p className="working">Filling in the key terms, about 20 seconds</p>;
  if (last.terms_status === "waiting" || last.terms_status === "failed")
    return s.space.mine ? (
      <div className="offer"><p className="small">{last.terms_status === "failed" ? "The key terms could not be filled in this time." : "A checklist of 16 usual contract terms, each with its exact quote and how common it is."}</p>
        <button className="button quiet" onClick={() => api.terms(id).then(() => { setN((x) => x + 1); s.recount(); }).catch((e: Error) => s.say(e.message))}>Fill in the key terms</button></div>
    ) : <p className="small">The key terms checklist wasn't filled in for this sample.</p>;
  const found = last.terms.filter((t) => t.found);
  return (
    <>
      {last.overview && <p>{last.overview}</p>}
      <ul className="terms">{found.map((t) => <TermRow key={t.key} t={t} />)}</ul>
      <p className="small">Not found: {last.terms.filter((t) => !t.found && !t.unverified).map((t) => t.name.toLowerCase()).join(", ")}.
        {last.terms.some((t) => t.unverified) && ` Could not be verified: ${last.terms.filter((t) => t.unverified).map((t) => t.name.toLowerCase()).join(", ")}.`}</p>
    </>
  );
  function TermRow({ t }: { t: Term }) {
    return <li><h4>{t.name}{t.one_sided && <em data-kind="unsure">One-sided</em>}{t.compare?.unusual && <em data-kind="unsure">Unusual wording</em>}</h4><p>{t.summary} <Cites quotes={t.quotes ?? []} open={(i) => s.open(plain(t.quotes ?? []), i)} /></p></li>;
  }
}

function Names() {
  const s = useStore();
  const [rows, setRows] = useState<Awaited<ReturnType<typeof api.entities>>>([]);
  const [keep, setKeep] = useState<number | null>(null);
  const load = () => api.entities(s.space.id).then(setRows).catch(() => {});
  useEffect(() => { load(); }, [s.space.id]);
  return (
    <div className="names"><p className="small">Names that mean the same party are joined.{s.space.mine && " Join or separate any that are wrong."}</p>
      <ul>{rows.map((e) => (
        <li key={e.id}><b>{e.name}</b><small>{e.documents} {e.documents === 1 ? "document" : "documents"}, {e.claims} statements</small>
          {e.aliases.map((a) => <span key={a}>{a}{s.space.mine && <button className="link" onClick={() => api.split(s.space.id, e.id, a).then(load)}>Separate</button>}</span>)}
          {s.space.mine && rows.length > 1 && (keep === null ? <button className="link" onClick={() => setKeep(e.id)}>Same as another</button> : keep === e.id ? <button className="link" onClick={() => setKeep(null)}>Cancel</button>
            : <button className="link" onClick={() => api.merge(s.space.id, keep, e.id).then(() => { setKeep(null); load(); })}>Join with {rows.find((x) => x.id === keep)?.name}</button>)}</li>
      ))}</ul></div>
  );
}
