import { ArrowRight, ChevronDown, CornerDownLeft, Pin, RotateCcw } from "lucide-react";
import { type FormEvent, type MouseEvent, useEffect, useRef, useState } from "react";
import { api, type Answer, ask, type Passage, type Point, type Quote } from "./api";
import { Waiting } from "./Queue";
import { litAnswer, plain, useHovered, useStore } from "./store";

interface Pending { question: string; step: string; passages: Passage[]; error?: string }

export function Ask() {
  const s = useStore();
  const [pending, setPending] = useState<Pending | null>(null);
  const [text, setText] = useState("");
  const [scope, setScope] = useState<string[]>([]);
  const list = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const busy = pending !== null && !pending.error;
  const answers = [...s.space.answers].sort((a, b) => Number(b.pinned) - Number(a.pinned));
  const docs = s.space.documents.filter((d) => d.status === "ready");

  useEffect(() => {
    const quote = (e: Event) => {
      setText(`About "${(e as CustomEvent<string>).detail.slice(0, 220)}": `);
      input.current?.focus();
    };
    const key = (e: KeyboardEvent) => {
      if (e.key === "/" && !(e.target as HTMLElement).closest("input, textarea")) {
        e.preventDefault();
        input.current?.focus();
      }
    };
    window.addEventListener("quote", quote);
    window.addEventListener("keydown", key);
    return () => { window.removeEventListener("quote", quote); window.removeEventListener("keydown", key); };
  }, []);
  useEffect(() => {
    const el = s.item ? document.getElementById(`a-${s.item}`) : pending ? list.current?.querySelector("article:last-of-type") : null;
    el?.scrollIntoView();
  }, [pending?.question, s.item, s.space.answers.length]);

  const send = async (question: string) => {
    question = question.trim();
    if (question.length < 3 || busy) return;
    setText("");
    setPending({ question, step: "Searching the documents", passages: [] });
    try {
      await ask(s.space.id, question, s.space.answers.slice(-3).map((a) => a.id), scope, (e) => {
        if (e.kind === "done") {
          s.patch((x) => ({ ...x, answers: [...x.answers, e.data] }));
          setPending(null);
          s.recount();
          s.go("ask", e.data.id);
          const i = e.data.points.findIndex((p) => p.quotes.length);
          if (i >= 0 && window.innerWidth > 900) s.open(litAnswer(e.data, i));
        } else if (e.kind === "failed") throw new Error(e.data.message);
        else setPending((p) => p && {
          ...p, passages: e.kind === "passages" ? e.data.items : p.passages,
          step: e.kind !== "step" ? p.step : e.data.name === "search" ? (e.data.queries?.length ?? 0) > 1 ? `Looking again for: ${e.data.queries!.join(", ")}` : "Searching the documents"
            : e.data.name === "read" ? `Reading ${e.data.passages} passages` : "Checking every quote and number",
        });
      });
    } catch (e) {
      setPending((p) => ({ question, step: "", passages: p?.passages ?? [], error: (e as Error).message }));
    }
  };
  // Questions each document can answer, written for it when the set is compared, taken in turn from each document.
  const ideas = suggestions(docs);
  const reading = s.space.busy > 0 || s.space.documents.some((d) => d.status === "queued" || d.status === "working");
  return (
    <div className="ask">
      <div className="scroll" ref={list}>
        {answers.length > 0 && <label className="check support-toggle"><input type="checkbox" checked={s.prefs.support} onChange={(e) => s.setPrefs({ support: e.target.checked })} />Show how each statement is supported</label>}
        {!answers.length && !pending && (
          <div className="ideas">
            <h2>Ask the {docs.length > 1 ? "documents" : "document"}</h2>
            {ideas.length > 0 ? <>
              <p>Every answer cites the exact sentence it rests on. Questions {docs.length > 1 ? "these documents" : "this document"} can answer:</p>
              {ideas.map((q) => <button key={q} onClick={() => send(q)}><span>{q}</span><ArrowRight size={15} aria-hidden /></button>)}
            </> : reading || !s.space.documents.length ? <>
              <p aria-live="polite">{s.space.documents.length ? "Questions about your files will appear here once they have been read." : "Upload your files, and questions about them will appear here once they have been read."}</p>
              {s.space.queue ? <Waiting q={s.space.queue} compact /> : s.space.documents.length > 0 && <div className="idea-wait" aria-hidden><i /><i /><i /></div>}
            </> : <p>Every answer cites the exact sentence it rests on. Ask about anything in {docs.length > 1 ? "these documents" : "this document"}.</p>}
          </div>
        )}
        {answers.map((a) => <AnswerCard key={a.id} a={a} />)}
        {pending && (
          <article className="answer">
            <h3>{pending.question}</h3>
            {pending.error ? <p className="error" role="alert">{pending.error} <button className="link" onClick={() => send(pending.question)}><RotateCcw size={14} />Try again</button></p>
              : <><p className="working" aria-live="polite">{pending.step}</p><ul className="reading">{pending.passages.slice(0, 6).map((p) => <li key={p.id}>{p.title}, {p.where} <small>p.{p.page}</small></li>)}</ul></>}
          </article>
        )}
      </div>
      <form onSubmit={(e: FormEvent) => { e.preventDefault(); send(text); }}>
        {docs.length > 1 && (
          <details className="scope"><summary>{scope.length ? `${scope.length} of ${docs.length} documents` : "All documents"}</summary>
            {docs.map((d) => <label className="check" key={d.id}><input type="checkbox" checked={!scope.length || scope.includes(d.id)} onChange={(e) => {
              const now = scope.length ? scope : docs.map((x) => x.id);
              const next = e.target.checked ? [...now, d.id] : now.filter((x) => x !== d.id);
              setScope(next.length === docs.length ? [] : next.length ? next : scope);
            }} />{d.filename}</label>)}
          </details>
        )}
        <div><textarea ref={input} rows={1} value={text} onChange={(e) => setText(e.target.value)} maxLength={500} aria-label="Your question"
          placeholder={answers.length ? "Ask a follow-up" : "What do you want to know?"} onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(text); } }} />
          <button className="button" disabled={busy || text.trim().length < 3} aria-label="Ask"><CornerDownLeft size={17} /></button></div>
      </form>
    </div>
  );
}

const SUPPORT: Record<string, string> = { direct: "Stated", multiple: "Stated in several documents", inferred: "Inferred", calculated: "Calculated", disputed: "In dispute", none: "Not supported" };
function support(p: Point): string {
  if (p.disputed.length) return "disputed";
  if (p.calculation) return "calculated";
  if (!p.quotes.length) return "none";
  return p.support === "inferred" ? "inferred" : new Set(p.quotes.map((q) => q.document)).size > 1 ? "multiple" : "direct";
}

function AnswerCard({ a }: { a: Answer }) {
  const s = useStore();
  const pointed = useHovered(a.id);
  const pin = () => {
    s.patch((x) => ({ ...x, answers: x.answers.map((y) => (y.id === a.id ? { ...y, pinned: !a.pinned } : y)) }));
    api.pin(a.id, !a.pinned).catch(() => {});
  };
  return (
    <article className="answer" id={`a-${a.id}`} data-on={s.item === a.id}>
      <h3>{a.question}<button className="icon" aria-pressed={a.pinned} onClick={pin} aria-label={a.pinned ? "Unpin" : "Pin this answer"} title={a.pinned ? "Unpin" : "Pin"}><Pin size={15} /></button></h3>
      {a.impact.length > 0 && <div className="notice-line">New evidence affects this answer: {a.impact.map((f) => <button key={f.id} className="link" onClick={() => s.go("investigate", f.id)}>{f.title}</button>)}</div>}
      {a.older && !a.impact.length && <p className="small">Documents were added after this answer. Ask again to include them.</p>}
      {a.status === "not_in_contract" && <p className="absent">Not in {s.space.documents.length > 1 ? "these documents" : "this document"}</p>}
      {a.status === "unverified" && <p className="absent">An answer was drafted, but its quotes didn't match the documents, so it isn't shown. Try asking in a different way.</p>}
      {a.status === "off_topic" && !a.points.length && <p>That doesn't look like a question about these documents.</p>}
      {a.lead_removed && a.status !== "unverified" && <p className="notice-line">The main part of this answer failed a check and was removed. What is left may be incomplete.</p>}
      {a.points.map((p, i) => (
        <div key={i} className="point" data-support={s.prefs.support ? support(p) : undefined} data-lit={pointed === i}>
          <p>{p.text} <Cites quotes={p.quotes} open={(n) => s.open(litAnswer(a, i), n)} /></p>
          {p.calculation && <Sum c={p.calculation} />}
          {s.prefs.support && <small>{SUPPORT[support(p)]}</small>}
        </div>
      ))}
      {a.conflicts.length > 0 && <div className="clash"><b>The documents disagree about this</b>{a.conflicts.map((c) => <button key={c.id} onClick={() => s.go("investigate", c.id)}>{c.title}</button>)}</div>}
      <Behind a={a} />
    </article>
  );
}

/** The evidence as it looks on the page, shown while pointing at a citation. */
export function Cites({ quotes, open }: { quotes: Quote[]; open: (n: number) => void }) {
  const s = useStore();
  const [peek, setPeek] = useState<{ q: Quote; x: number; y: number } | null>(null);
  const many = s.space.documents.length > 1;
  const spots = quotes.filter((q, i) => quotes.findIndex((o) => o.document === q.document && o.page === q.page) === i);
  const show = (q: Quote) => (e: MouseEvent | React.FocusEvent) => {
    const r = (e.currentTarget as HTMLElement).getBoundingClientRect();
    if (q.boxes.length && window.matchMedia("(hover: hover)").matches) setPeek({ q, x: Math.min(r.left, window.innerWidth - 440), y: r.bottom + 190 > window.innerHeight ? r.top - 198 : r.bottom + 8 });
  };
  const b = peek?.q.boxes[0];
  const top = b ? Math.max(0, Math.min(...b.rects.map((r) => r[1])) - 0.03) : 0;
  return (
    <>
      {spots.map((q, i) => (
        <button key={i} className="cite" onMouseEnter={show(q)} onMouseLeave={() => setPeek(null)} onFocus={show(q)} onBlur={() => setPeek(null)}
          onClick={() => { setPeek(null); open(quotes.indexOf(q)); }} aria-label={`Evidence: ${s.doc(q.document)?.title}, page ${q.page}`}>
          {many && <span>{short(s.doc(q.document))}</span>}p.{q.page}
        </button>
      ))}
      {peek && b && (
        <span className="peek" style={{ left: peek.x, top: peek.y }} role="tooltip">
          <span className="peek-page"><img src={api.image(peek.q.document, b.page, 800)} alt="" style={{ transform: `translateY(${-top * 100}%)` }} />
            <span className="peek-marks" style={{ aspectRatio: "612 / 792", transform: `translateY(${-top * 100}%)` }}>{b.rects.map((r, i) => <i key={i} style={{ left: `${r[0] * 100}%`, top: `${r[1] * 100}%`, width: `${(r[2] - r[0]) * 100}%`, height: `${(r[3] - r[1]) * 100}%` }} />)}</span>
          </span>
          <b>{s.doc(peek.q.document)?.title}</b><small>Page {b.page}{peek.q.where && `, ${peek.q.where}`}{peek.q.cell && `. Table row "${peek.q.cell.row}", column "${peek.q.cell.col}"`}. Quote found in the document.</small>
        </span>
      )}
    </>
  );
}
const short = (d?: { kind: string; filename: string }) => (d?.filename.replace(/\.pdf$/i, "").replace(/^\d+[\s_-]+/, "") ?? "").slice(0, 22);

function Sum({ c }: { c: NonNullable<Point["calculation"]> }) {
  const s = useStore();
  return (
    <p className="sum">
      {c.formula.split(/([a-z]\w*)/i).map((part, i) => {
        const x = c.inputs.find((y) => y.name === part);
        return x ? <button key={i} onClick={() => s.open(plain([x.quote]))} title="Show where this number comes from">{x.raw}</button> : <span key={i}>{part.replace("*", "×").replace("/", "÷")}</span>;
      })}{" = "}<b>{c.shown}</b><small>Worked out by the app, not the model</small>
    </p>
  );
}

const STEP: Record<string, string> = { search: "Search", read: "Read", check: "Check" };
function Behind({ a }: { a: Answer }) {
  const s = useStore();
  const [open, setOpen] = useState(false);
  const used = new Set(a.points.flatMap((p) => p.quotes.map((q) => `${q.document}:${q.page}`)));
  const total = a.trace.reduce((n, t) => n + t.ms, 0);
  return (
    <div className="behind">
      <button className="toggle" aria-expanded={open} onClick={() => setOpen(!open)}>How this was found <ChevronDown size={14} /></button>
      {open && (
        <div>
          <div className="timing">{a.trace.map((t, i) => <span key={i} style={{ flexGrow: Math.max(t.ms, total * 0.04) }} data-step={t.step}>{STEP[t.step] ?? t.step} {(t.ms / 1000).toFixed(1)}s</span>)}</div>
          <p>Searched for: {a.searches.map((q) => `"${q}"`).join(", ")}.{a.removed > 0 && ` ${a.removed} unsupported point${a.removed > 1 ? "s were" : " was"} removed.`}</p>
          <div className="wide"><table><thead><tr><th>Passage</th><th title="Position in the keyword ranking">Keyword</th><th title="Position in the embedding ranking">Meaning</th><th title="Cross-encoder score">Rerank</th></tr></thead>
            <tbody>{a.passages.map((p) => (
              <tr key={p.id} data-used={used.has(`${p.document}:${p.page}`)}><td><button className="link" onClick={() => s.openDoc(p.document, p.page)}>{p.title}, {p.where}</button> <small>p.{p.page}</small></td><td>{p.keyword_rank ?? "none"}</td><td>{p.vector_rank ?? "none"}</td><td>{p.score?.toFixed(1) ?? "added"}</td></tr>
            ))}</tbody></table></div>
          <p className="small">Answered by {a.model}, {a.tokens[0].toLocaleString()} tokens in, {a.tokens[1].toLocaleString()} out.</p>
        </div>
      )}
    </div>
  );
}

/** Up to four suggested questions, one from each document in turn, so a set is not all about its longest file. */
function suggestions(docs: { asks?: string[] }[]): string[] {
  const lists = docs.map((d) => d.asks ?? []);
  const out: string[] = [];
  for (let i = 0; out.length < 4 && lists.some((l) => i < l.length); i++)
    for (const l of lists) if (l[i] && !out.includes(l[i]) && out.length < 4) out.push(l[i]);
  return out;
}
