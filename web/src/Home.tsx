import { ArrowRight, Check, FolderOpen, Lock, Play, Trash2, Upload } from "lucide-react";
import { type DragEvent, useEffect, useMemo, useRef, useState } from "react";
import { api, type Evals, type Finding, type Info, type Source, type Space, type SpaceCard } from "./api";
import { BRAND } from "./brand";
import { Meter } from "./Meter";
import { num, STAGES, secs, tokens } from "./Run";
import { Footer, Header } from "./Shell";
import { readPrefs } from "./store";
import { clearSending, send } from "./upload";

export const jump = (id: string) => document.getElementById(id)?.scrollIntoView({ behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });

export function Home() {
  const [info, setInfo] = useState<Info | null>(null);
  const [spaces, setSpaces] = useState<{ mine: SpaceCard[]; samples: SpaceCard[] }>({ mine: [], samples: [] });
  const [demo, setDemo] = useState<Space | null>(null);
  const [evals, setEvals] = useState<Evals | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    document.documentElement.dataset.theme = readPrefs().dark ? "dark" : "light";
    api.info().then(setInfo).catch(() => {});
    api.evals().then(setEvals).catch(() => {});
    api.spaces().then((x) => {
      setSpaces(x);
      const first = [...x.samples].sort((a, b) => b.open - a.open)[0];
      if (first) api.space(first.id).then(setDemo).catch(() => {});
    }).catch((e: Error) => setError(e.message));
  }, []);
  const remove = async (w: SpaceCard) => {
    if (!window.confirm(`Delete "${w.name}" and everything in it now?`)) return;
    await api.removeSpace(w.id).catch((e: Error) => setError(e.message));
    setSpaces((s) => ({ ...s, mine: s.mine.filter((x) => x.id !== w.id) }));
  };
  return (
    <>
      <Header><Meter a={info?.allowance} /></Header>
      <main className="land">
        <section className="hero">
          <div className="pitch">
            <h1>Find where your documents <mark>contradict</mark> each other</h1>
            <p className="lead">Contracts, amendments, orders and invoices drift apart. {BRAND.name} reads the whole set, finds where amounts, dates and duties clash, and shows both originals side by side.</p>
            <Drop info={info} demo={demo} />
            {error && <p className="error" role="alert">{error}</p>}
          </div>
          <Stage space={demo} />
          <ul className="tech" aria-label="Built with">{["Multi-document RAG", "Hybrid retrieval", "Cross-encoder reranking", "DeBERTa NLI", "LLM-as-judge", "LangGraph", "pgvector", "MCP server", "Evals"].map((x) => <li key={x}><button onClick={() => jump(x === "Evals" ? "proof" : "how")}>{x}</button></li>)}</ul>
        </section>

        {spaces.mine.length > 0 && (
          <section className="mine">
            <h2>Your documents</h2>
            <ul>{spaces.mine.map((w) => (
              <li key={w.id}>
                <a href={`#/s/${w.id}`}><FolderOpen size={18} /><span><strong>{w.name}</strong><small>{w.documents} {w.documents === 1 ? "document" : "documents"}, {w.open} open {w.open === 1 ? "finding" : "findings"}, deleted {until(w.expires_at)}</small></span></a>
                <button className="icon" onClick={() => remove(w)} aria-label={`Delete ${w.name}`}><Trash2 size={17} /></button>
              </li>
            ))}</ul>
          </section>
        )}

        <Cases samples={spaces.samples} />
        <Pipeline demo={demo} info={info} />
        <Proof evals={evals} />
        <Abilities />
        <Stack />
        <section className="closing">
          <h2>Try it on a set you know well</h2>
          <p>An agreement and its latest amendment is enough. You will see in about a minute whether they still match.</p>
          <button className="button big" onClick={() => { window.scrollTo({ top: 0, behavior: "smooth" }); }}><Upload size={18} />Upload PDFs</button>
        </section>
      </main>
      <Footer />
    </>
  );
}

function until(at: string | null): string {
  if (!at) return "later";
  const h = Math.max(0, Math.round((new Date(at).getTime() - Date.now()) / 3.6e6));
  return h < 1 ? "within the hour" : `in ${h} hour${h === 1 ? "" : "s"}`;
}

function Drop({ info, demo }: { info: Info | null; demo: Space | null }) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const take = async (list?: FileList | null) => {
    const files = [...(list ?? [])];
    if (!files.length || busy) return;
    setError("");
    setBusy(true);
    let id = "";
    try {
      const base = files[0].name.replace(/\.pdf$/i, "");
      id = (await api.create((files.length === 1 ? base : `${base} and ${files.length - 1} more`).slice(0, 80))).id;
      // The set opens as soon as the first file is in, and the rest follow while the reader watches.
      await send(id, files, info, () => { window.location.hash = `#/s/${id}/${files.length > 1 ? "investigate" : "ask"}`; });
    } catch (e) {
      if (id) api.removeSpace(id).catch(() => {});
      clearSending();
      setError((e as Error).message);
      setBusy(false);
    }
  };
  return (
    <div className="drop" data-over={over} onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
      onDrop={(e: DragEvent) => { e.preventDefault(); setOver(false); take(e.dataTransfer.files); }}>
      <input ref={input} type="file" accept="application/pdf,.pdf" multiple hidden onChange={(e) => { take(e.target.files); e.target.value = ""; }} />
      <div>
        <button className="button big" onClick={() => input.current?.click()} disabled={busy}><Upload size={18} />{busy ? "Uploading" : "Upload PDFs"}</button>
        {demo && <a className="button big quiet" href={`#/s/${demo.id}/investigate`}><Play size={16} />Open a live example</a>}
      </div>
      <p className="small"><Lock size={13} />No account. Up to {info?.max_documents ?? 10} PDFs of {info?.max_pages ?? 80} pages, deleted after {info?.retention_hours ?? 24} hours.</p>
      {error && <p className="error" role="alert">{error}</p>}
    </div>
  );
}

// -- the demonstration: real pages and real findings from the sample set -----------------------------------

const pairOf = (f: Finding) => {
  const s = f.sources.filter((q) => q.stance !== "context" && q.boxes.length);
  return [s[0], s.find((q) => q.document !== s[0]?.document)].filter(Boolean) as Source[];
};
const best = (space: Space | null, n: number) => (space?.findings ?? []).filter((f) => f.verification === "verified" && pairOf(f).length === 2)
  .sort((a, b) => Number(b.severity === "critical") - Number(a.severity === "critical")).slice(0, n);
const STEPS = ["Read the layout", "Pull out statements", "Compare", "Verify"];

function Stage({ space }: { space: Space | null }) {
  const found = useMemo(() => best(space, 4), [space]);
  const still = useMemo(() => window.matchMedia("(prefers-reduced-motion: reduce)").matches, []);
  const [tick, setTick] = useState(still ? 3 : 0);
  const [held, setHeld] = useState(false);
  useEffect(() => {
    if (still || held || !found.length) return;
    const t = window.setTimeout(() => setTick((x) => x + 1), [1500, 1300, 1300, 4200][tick % 4]);
    return () => window.clearTimeout(t);
  }, [tick, held, still, found.length]);
  const f = found[Math.floor(tick / 4) % Math.max(1, found.length)];
  const step = tick % 4;
  if (!f) return <div className="stage" aria-hidden />;
  const [a, b] = pairOf(f);
  return (
    <div className="stage" onMouseEnter={() => setHeld(true)} onMouseLeave={() => setHeld(false)} data-step={step}>
      <ol className="stage-steps">{STEPS.map((x, i) => <li key={x} data-on={i === step} data-done={i < step}>{x}</li>)}</ol>
      <div className="stage-pages" key={f.id}><Clip q={a} step={step} /><Clip q={b} step={step} /><span className="stage-vs" data-on={step >= 2}>≠</span></div>
      <div className="stage-card" data-on={step === 3}>
        <span className="tags"><em data-kind={f.category}>{f.category === "outdated information" ? "Out of date" : f.category === "numerical discrepancy" ? "Numbers differ" : "Contradiction"}</em>{f.severity === "critical" && <em data-kind="critical">Critical</em>}</span>
        <strong>{f.title}</strong>
        <p>{f.explanation}</p>
        <a href={`#/s/${space!.id}/investigate/${f.id}`}>See it on the pages <ArrowRight size={15} /></a>
      </div>
      <div className="stage-foot"><span className="dots">{found.map((x, i) => <button key={x.id} aria-label={x.title} aria-pressed={x === f} onClick={() => setTick(i * 4 + 3)} />)}</span><small>From the live example, {space!.documents.length} documents</small></div>
    </div>
  );
}

/** Part of a page around the evidence, with the layout blocks the parser found there. */
function Clip({ q, step }: { q: Source; step: number }) {
  const b = q.boxes[0];
  const [blocks, setBlocks] = useState<{ type: string; box: number[] }[]>([]);
  useEffect(() => { api.words(q.document, b.page).then((d) => setBlocks(d.blocks)).catch(() => {}); }, [q.document, b.page]);
  const pct = (r: number[]) => ({ left: `${r[0] * 100}%`, top: `${r[1] * 100}%`, width: `${(r[2] - r[0]) * 100}%`, height: `${(r[3] - r[1]) * 100}%` });
  const shift = Math.min(0.7, Math.max(0, b.rects[0][1] - 0.1));
  // Zoomed in far enough to read, and moved sideways so the evidence stays in view.
  const zoom = 1.9;
  const side = Math.min(zoom - 1, Math.max(0, b.rects[0][0] * zoom - 0.06));
  return (
    <figure className="clip">
      <figcaption>{q.filename.replace(/\.pdf$/i, "")}<small>page {b.page}</small></figcaption>
      <div className="clip-view"><div style={{ width: `${zoom * 100}%`, transform: `translate(${(-side / zoom) * 100}%, ${-shift * 100}%)` }}>
        <img src={api.image(q.document, b.page, 1100)} alt={`${q.filename}: ${q.text}`} />
        {blocks.map((x, i) => <span key={i} className="block" data-type={x.type} data-dim={step > 0} style={{ ...pct(x.box), animationDelay: `${Math.max(0, x.box[1] - shift) * 1600}ms` }}><em>{x.type}</em></span>)}
        {step >= 1 && b.rects.map((r, i) => <span key={i} className="lit" data-mark={q.stance} data-active style={{ ...pct(r), animationDelay: `${i * 120}ms` }} />)}
        {step === 0 && <i className="beam" />}
      </div></div>
      <b data-mark={q.stance} data-on={step >= 1}>{q.side}</b>
    </figure>
  );
}

// -- who it is for ---------------------------------------------------------------------------------------------

const CASES = [
  { key: "Harbor", who: "Agencies and freelancers", job: "Check a statement of work against the master agreement before you invoice", asks: ["Which payment term applies?", "Who owns the source code?", "Can we bill travel?"] },
  { key: "lease", who: "Office and property managers", job: "Reconcile a lease with its amendment, the building rules and the rent statement", asks: ["What is the rent now?", "Who fixes the air conditioning?", "When is the deposit returned?"] },
  { key: "Canning", who: "Buyers and operations teams", job: "Catch differences between a purchase agreement, the order confirmation and the data sheet", asks: ["Which delivery date counts?", "Will it run on our power supply?", "How long is the warranty?"] },
];
function Cases({ samples }: { samples: SpaceCard[] }) {
  const shown = CASES.map((c) => ({ ...c, set: samples.find((x) => x.name.toLowerCase().includes(c.key.toLowerCase())) })).filter((c) => c.set);
  const [at, setAt] = useState(0);
  const [cache, setCache] = useState<Record<string, Space>>({});
  const c = shown[at];
  useEffect(() => { if (c?.set && !cache[c.set.id]) api.space(c.set.id).then((x) => setCache((m) => ({ ...m, [x.id]: x }))).catch(() => {}); }, [c?.set?.id]);
  if (!c) return null;
  const space = cache[c.set!.id];
  const others = samples.filter((x) => !shown.some((y) => y.set?.id === x.id));
  return (
    <section id="who">
      <header className="sec"><h2>For anyone who signs, pays or manages from more than one document</h2><p>One paper says 30 days, another says 45, and nobody notices until the invoice is late. Pick the situation closest to yours and open the real result.</p></header>
      <div className="cases">
        <ul role="tablist">{shown.map((x, i) => <li key={x.key}><button role="tab" aria-selected={i === at} onClick={() => setAt(i)}><b>{x.who}</b><span>{x.job}</span></button></li>)}</ul>
        <div className="case" role="tabpanel">
          <div className="case-docs">{space?.documents.map((d) => <a key={d.id} href={`#/s/${space.id}/library`} title={d.filename}><img src={api.image(d.id, 1, 260)} alt="" loading="lazy" /><small>{d.filename.replace(/\.pdf$/i, "")}</small></a>)}</div>
          <ul className="case-found">{space?.findings.filter((f) => f.verification !== "computed").slice(0, 4).map((f) => (
            <li key={f.id}><a href={`#/s/${space.id}/investigate/${f.id}`}><strong>{f.title}</strong><span>{[...new Set(f.sources.filter((q) => q.stance !== "context").map((q) => q.filename.replace(/\.pdf$/i, "")))].slice(0, 2).join(" and ")}</span><ArrowRight size={15} /></a></li>
          ))}</ul>
          <div className="case-foot"><span>You can also ask: {c.asks.map((q) => <q key={q}>{q}</q>)}</span>{space && <a className="button" href={`#/s/${space.id}/investigate`}>Open all {space.findings.length} findings</a>}</div>
        </div>
      </div>
      {others.length > 0 && <p className="more-sets">Or read a real public filing: {others.map((x) => <a key={x.id} href={`#/s/${x.id}`}>{x.name}</a>)}</p>}
    </section>
  );
}

// -- how it works ----------------------------------------------------------------------------------------------

function Pipeline({ demo, info }: { demo: Space | null; info: Info | null }) {
  const p = demo?.pipeline ?? {};
  const used = tokens(p);
  const ran = STAGES.some((x) => p[x.key]);
  return (
    <section id="how" className="night"><div>
      <header className="sec"><h2>Seven stages, and only two of them call an LLM</h2><p>Small local models do the reading and the first screening on a CPU. The LLM is kept for the judgement they can't make, and code checks what it says.</p></header>
      <ol className="flow">{STAGES.map((x, i) => { const r = p[x.key]; const llm = x.key === "screen" || x.key === "check"; return (
        <li key={x.key} data-llm={llm}><small>{i + 1}</small><b>{x.name}</b><p>{x.does}</p><code>{llm && info?.model ? `${info.model}, structured output` : x.tech}</code>{r && <span>{x.count(p)}<em>{secs(r.ms)}</em></span>}</li>
      ); })}</ol>
      {ran && demo && (
        <dl className="flow-sum">
          <div><dd>{num(p.parse?.n ?? 0)}</dd><dt>pages in the live example</dt></div>
          <div><dd>{num(Number(p.nli?.detail?.[0]?.possible ?? 0))}</dd><dt>statement pairs that could clash</dt></div>
          <div><dd>{num(p.check?.n ?? 0)}</dd><dt>reach the LLM judge</dt></div>
          <div><dd>{num(used)}</dd><dt>LLM tokens for the whole set</dt></div>
        </dl>
      )}
      <ul className="guards">
        <li><b>Every quote is found on the page</b>A finding or answer whose words aren't in the document is thrown away.</li>
        <li><b>Numbers are compared by code</b>72 hours equals three days, and $8,400 doesn't equal $10,750, whatever a model says.</li>
        <li><b>The newest file never wins by default</b>One document only overrides another if its own words say so.</li>
        <li><b>Instructions inside a PDF are ignored</b>Documents are fenced off as quoted material, which guards against prompt injection.</li>
      </ul>
    </div></section>
  );
}

// -- measurements ------------------------------------------------------------------------------------------------

function Proof({ evals }: { evals: Evals | null }) {
  const rows = evals?.retrieval?.results.filter((r) => r.scope === "contract") ?? [];
  const at = (f: (r: (typeof rows)[0]) => boolean) => rows.find(f)?.all.recall[3] ?? 0;
  const bars: [string, number][] = [
    ["Fixed-size chunks, vector search", at((r) => r.chunking === "fixed" && r.mode === "dense")], ["Fixed-size chunks, hybrid search", at((r) => r.chunking === "fixed" && r.mode === "hybrid")],
    ["Clause-aware chunks, hybrid search", at((r) => r.chunking === "clause" && !r.tuned && !r.context && r.mode === "hybrid")], ["Plus fine-tuned queries and reranking", at((r) => r.tuned && r.mode === "fused")],
  ];
  if (!rows.length) return null;
  return (
    <section id="proof">
      <header className="sec"><h2>Measured, with the misses left in</h2><p>Scored on documents whose right answers are known, with no model marking its own work.</p></header>
      <div className="proof">
        <figure><figcaption><b>Retrieval recall@8</b>How often the right clause is in the top 8 passages. {evals!.retrieval!.questions} expert-labelled questions.</figcaption>
          <ul className="bars">{bars.map(([name, v], i) => <li key={name} data-own={i === bars.length - 1}><span>{name}</span><i><i style={{ width: `${v}%` }} /></i><b>{v.toFixed(1)}%</b></li>)}</ul></figure>
        {evals?.realsets ? <figure><figcaption><b>Conflicts in real contracts</b>{evals.realsets.sets} CUAD contracts with conflicts planted from CLAUSE (EACL 2026), and correct restatements as traps. None was used to build the app.</figcaption>
          <dl className="marks">
            <div><dd>{Math.round(evals.realsets.after.recall * evals.realsets.planted)} of {evals.realsets.planted}</dd><dt>planted conflicts found, up from {Math.round(evals.realsets.before.recall * 100)}%</dt></div>
            <div><dd>{evals.realsets.after.traps_flagged}</dd><dt>traps flagged</dt></div>
            <div><dd>{evals.realsets.after.tokens_per_set.toLocaleString("en-US")}</dd><dt>LLM tokens per document set</dt></div>
          </dl></figure>
          : evals?.conflicts && <figure><figcaption><b>Conflict detection</b>{evals.conflicts.documents} documents written with planted conflicts, and traps that only look like conflicts.</figcaption>
          <dl className="marks">{evals.conflicts.summary.map((x) => <div key={x.label}><dd>{x.value}</dd><dt>{x.label}</dt></div>)}</dl></figure>}
      </div>
      <a className="text-link" href="#/accuracy">See every test, including what it got wrong <ArrowRight size={15} /></a>
    </section>
  );
}

// -- what else it does ---------------------------------------------------------------------------------------------

const ABILITIES: [string, string, string][] = [
  ["Ask the whole set", "Answers stream in with a citation on every point. Click one and the page opens with the sentence lit up.", "Agentic RAG, LangGraph, SSE"],
  ["Pick any part of a page", "Click a table to get clean rows, JSON or Excel. Totals are added up for you.", "Layout analysis, table extraction"],
  ["Check a text against the documents", "Paste an email or a summary. Each sentence comes back as supported, contradicted or not covered.", "Claim verification, grounded generation"],
  ["See how a term moved", "Rent, dates and limits on a timeline, with the document that set each value.", "Entity resolution, temporal reasoning"],
  ["Take a document out", "See which findings and answers would fall without it, before you argue from it.", "Provenance graph"],
  ["Use it from your own assistant", "Claude, Cursor or any MCP client can search your set and list its conflicts.", "MCP server, streamable HTTP"],
];
function Abilities() {
  return (
    <section id="features"><header className="sec"><h2>Once the set is read, you can work with it</h2></header>
      <ul className="abilities">{ABILITIES.map(([name, text, tech]) => <li key={name}><h3>{name}</h3><p>{text}</p><code>{tech}</code></li>)}</ul></section>
  );
}

const STACK: [string, string[]][] = [
  ["Retrieval", ["pgvector", "BM25", "Reciprocal rank fusion", "Cross-encoder reranking", "Fine-tuned query adapter"]],
  ["Models", ["Claude Sonnet", "bge-small-en-v1.5", "DeBERTa-v3 NLI", "Ettin reranker", "ONNX Runtime int8", "PyTorch"]],
  ["Orchestration", ["LangGraph", "MCP", "Structured outputs", "LLM-as-judge", "Guardrails"]],
  ["Evaluation", ["CUAD", "ContractNLI", "Planted-conflict suite", "OpenTelemetry", "Arize Phoenix"]],
  ["Application", ["FastAPI", "PostgreSQL 16", "React", "TypeScript", "Docker", "Server-sent events"]],
];
function Stack() {
  return (
    <section id="stack"><header className="sec"><h2>What it is built with</h2></header>
      <dl className="stack">{STACK.map(([name, items]) => <div key={name}><dt>{name}</dt><dd>{items.map((x) => <span key={x}><Check size={13} />{x}</span>)}</dd></div>)}</dl></section>
  );
}

export function Bar({ label, value, strong }: { label: string; value: number; strong?: boolean }) {
  return <span className={`bar-row ${strong ? "strong" : ""}`}><span>{label}</span><span className="track"><span style={{ width: `${value}%` }} /></span><b>{Math.round(value)}%</b></span>;
}
