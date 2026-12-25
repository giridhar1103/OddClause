import { ArrowLeft, ArrowRight, Check, ChevronRight, Columns2, Download, FileText, Redo2, Undo2 } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { api, type Change, type Finding, type FindingDetail, type Source } from "./api";
import { Pick } from "./Pick";
import { queueNote } from "./Queue";
import { litFinding, type Pane, useStore } from "./store";

const STATES: { key: string; name: string; test: (f: Finding) => boolean }[] = [
  { key: "open", name: "Open", test: (f) => f.review === "open" },
  { key: "critical", name: "Critical", test: (f) => f.review === "open" && f.severity === "critical" },
  { key: "unsure", name: "To decide", test: (f) => f.review === "open" && f.verification === "uncertain" },
  { key: "done", name: "Resolved", test: (f) => f.review !== "open" },
];
const NAMES: Record<string, string> = {
  "direct contradiction": "Contradiction", "numerical discrepancy": "Numbers differ", "outdated information": "Out of date",
  "potential contradiction": "Possible conflict", "missing information": "Missing paper", "duplicate document": "Copy or version",
  "extraction error": "Unreadable page",
};
const CHECKED: Record<string, string> = {
  verified: "Checked twice against the original text", uncertain: "The documents don't settle this", computed: "Found by calculation",
};

/** The finding last opened, so the list can mark what the pages beside it still show. */
let lastSeen = "";

const day = (iso: string) => new Date(`${iso}T00:00`).toLocaleDateString("en-US", { year: "numeric", month: "short", day: "numeric" });

/** One entry per position taken, so five invoices saying the same thing read as one side. */
function sides(f: Finding) {
  const out = new Map<string, Source[]>();
  for (const q of f.sources) if (q.stance !== "context" && !(f.verification === "computed" && q.stance === "supporting"))
    out.set(q.side.toLowerCase(), [...(out.get(q.side.toLowerCase()) ?? []), q]);
  return [...out.values()];
}

export function Investigate() {
  const s = useStore();
  const [filter, setFilter] = useState("open");
  const [doc, setDoc] = useState("");
  const [kind, setKind] = useState("");
  const [extra, setExtra] = useState<"" | "cleared" | "without">("");
  const shown = useMemo(() => s.space.findings.filter((f) => STATES.find((x) => x.key === filter)!.test(f) && (!kind || f.category === kind) && (!doc || f.sources.some((q) => q.document === doc))), [s.space.findings, filter, kind, doc]);
  const kinds = [...new Set(s.space.findings.map((f) => f.category))];
  const chosen = s.finding(s.item);

  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).closest("input, textarea, select, dialog")) return;
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
        e.preventDefault();
        return step(e.shiftKey);
      }
      if (e.ctrlKey || e.metaKey) return;
      const i = shown.findIndex((f) => f.id === s.item);
      if (e.key === "j" && shown[i + 1]) s.go("investigate", shown[i + 1].id);
      if (e.key === "k" && shown[i - 1]) s.go("investigate", shown[i - 1].id);
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  });
  const step = async (redo: boolean) => {
    if (!s.space.mine) return;
    const r = await api.undo(s.space.id, redo).catch(() => null);
    if (r?.finding) {
      s.say(redo ? "Done again" : "Undone");
      s.refresh();
    }
  };

  if (chosen) {
    const i = shown.findIndex((f) => f.id === chosen.id);
    return <Detail key={chosen.id} f={chosen} prev={shown[i - 1]?.id} next={i >= 0 ? shown[i + 1]?.id : undefined} />;
  }
  return (
    <div className="scroll">
      <header className="panel-head">
        <h2>Findings</h2>
        <button className="icon" onClick={() => step(false)} disabled={!s.space.can_undo || !s.space.mine} title="Undo (Ctrl Z)" aria-label="Undo the last decision"><Undo2 size={16} /></button>
        <button className="icon" onClick={() => step(true)} disabled={!s.space.can_redo || !s.space.mine} title="Redo" aria-label="Redo the last decision"><Redo2 size={16} /></button>
      </header>
      {s.space.busy > 0 && <p className="status-line" aria-live="polite"><i />{s.space.queue ? queueNote(s.space.queue) : s.space.analysis === "working" && s.space.analysis_note ? s.space.analysis_note : "Reading the documents"}</p>}
      {s.space.analysis === "failed" && <p className="error">{s.space.analysis_note}</p>}
      {s.space.findings.length > 0 && (
        <>
          <div className="tally" role="group" aria-label="Show">{STATES.map((x) => {
            const n = s.space.findings.filter(x.test).length;
            return <button key={x.key} aria-pressed={filter === x.key} data-tone={x.key} data-zero={n === 0} onClick={() => setFilter(x.key)}><b>{n}</b><span>{x.name}</span></button>;
          })}</div>
          <div className="filters">
            <Pick label="Kind" value={kind} onChange={setKind} choices={[{ value: "", label: "Every kind" }, ...kinds.map((k) => ({ value: k, label: NAMES[k] ?? k, hint: String(s.space.findings.filter((f) => f.category === k).length) }))]} />
            {s.space.documents.length > 1 && <Pick label="In" value={doc} onChange={setDoc} choices={[{ value: "", label: "All documents" }, ...s.space.documents.map((d) => ({ value: d.id, label: d.filename.replace(/\.pdf$/i, "") }))]} />}
            {(kind || doc) && <button className="link clear" onClick={() => { setKind(""); setDoc(""); }}>Clear</button>}
          </div>
        </>
      )}
      <ul className="feed">
        {shown.map((f) => <li key={f.id}><FindingCard f={f} /></li>)}
      </ul>
      {!shown.length && !s.space.busy && (
        <p className="nothing">{s.space.findings.length ? "Nothing here with these filters." : s.space.documents.length > 1 ? "No disagreements were found between these documents." : "Add a second document to compare it with this one."}</p>
      )}
      {!s.space.busy && s.space.documents.length > 1 && (
        <div className="extras">
          <button aria-expanded={extra === "without"} onClick={() => setExtra(extra === "without" ? "" : "without")}><ChevronRight size={15} />What if a document wasn't here?</button>
          {extra === "without" && <Without />}
          <button aria-expanded={extra === "cleared"} onClick={() => setExtra(extra === "cleared" ? "" : "cleared")}><ChevronRight size={15} />Differences that turned out to be fine</button>
          {extra === "cleared" && <Cleared />}
          <a href={`./api/workspaces/${s.space.id}/report.html`} target="_blank" rel="noreferrer"><FileText size={15} />Open the report, ready to print</a>
          <a href={`./api/workspaces/${s.space.id}/findings.csv`}><Download size={15} />Download findings as a spreadsheet</a>
        </div>
      )}
    </div>
  );
}

export function FindingCard({ f }: { f: Finding }) {
  const s = useStore();
  // One position for each document here. The finding itself lists every source.
  const all = sides(f).filter((g, i, x) => x.findIndex((o) => o[0].document === g[0].document && o[0].stance === g[0].stance) === i);
  // The finding last opened stays marked while the viewer still shows one of its documents.
  const current = lastSeen === f.id && s.panes.some((p) => f.sources.some((q) => q.document === p.doc));
  const ref = useRef<HTMLButtonElement>(null);
  useEffect(() => { if (current) ref.current?.scrollIntoView({ block: "nearest" }); }, []);
  return (
    <button className="finding" ref={ref} data-severity={f.severity} data-unsure={f.verification === "uncertain"} data-done={f.review !== "open"}
      aria-current={current || undefined} onClick={() => s.go("investigate", f.id)}>
      <strong>{f.title}</strong>
      <Meta f={f} />
      {all.length > 1 && (
        <span className="sides" data-count={Math.min(all.length, 4)}>
          {all.slice(0, 4).map((g) => <span key={g[0].side} data-mark={g[0].stance}><span className="said">{g[0].side}</span><small>{[...new Set(g.map((q) => q.kind || q.title))].join(", ")}</small></span>)}
        </span>
      )}
    </button>
  );
}

/** Kind, severity and state as one quiet line of small capitals. */
function Meta({ f }: { f: Finding }) {
  return (
    <span className="meta">
      <span>{NAMES[f.category] ?? f.category}</span>
      {f.severity === "critical" && <span data-tone="critical">Critical</span>}
      {f.verification === "uncertain" && f.review === "open" && <span data-tone="unsure">To decide</span>}
      {f.review !== "open" && <span data-tone="done">{f.review}</span>}
      {f.reopened && <span data-tone="unsure">Reopened</span>}
    </span>
  );
}

function Cleared() {
  const s = useStore();
  const [rows, setRows] = useState<Awaited<ReturnType<typeof api.cleared>> | null>(null);
  useEffect(() => { api.cleared(s.space.id).then(setRows).catch(() => setRows([])); }, [s.space.id]);
  if (!rows) return null;
  if (!rows.length) return <p className="small">None so far.</p>;
  return <ul className="cleared">{rows.map((r, i) => <li key={i}><p>{r.a} <small>{r.a_title}</small></p><p>{r.b} <small>{r.b_title}</small></p><b>{r.why}</b></li>)}</ul>;
}

function Without() {
  const s = useStore();
  const [out, setOut] = useState<string[]>([]);
  const [r, setR] = useState<Awaited<ReturnType<typeof api.without>> | null>(null);
  useEffect(() => {
    if (!out.length) return setR(null);
    api.without(s.space.id, out).then(setR).catch(() => {});
  }, [out, s.space.id]);
  return (
    <div className="without">
      <p className="small">Leave documents out to see what depends on them. Nothing is changed.</p>
      {s.space.documents.map((d) => (
        <label className="check" key={d.id}><input type="checkbox" checked={out.includes(d.id)} onChange={(e) => setOut(e.target.checked ? [...out, d.id] : out.filter((x) => x !== d.id))} />{d.filename}</label>
      ))}
      {r && (
        <div aria-live="polite">
          <p><b>{r.gone.length}</b> {r.gone.length === 1 ? "finding" : "findings"} would disappear{r.gone.length ? ":" : "."}</p>
          <ul>{r.gone.map((f) => <li key={f.id}>{f.title}</li>)}</ul>
          {r.weaker.length > 0 && <><p><b>{r.weaker.length}</b> would lose a source:</p><ul>{r.weaker.map((f) => <li key={f.id}>{f.title}</li>)}</ul></>}
          {r.answers.length > 0 && <><p><b>{r.answers.length}</b> {r.answers.length === 1 ? "answer" : "answers"} would lose evidence:</p><ul>{r.answers.map((a) => <li key={a.id}>{a.question} ({a.lost} of {a.points} points)</li>)}</ul></>}
        </div>
      )}
    </div>
  );
}

// -- one finding --------------------------------------------------------------------------------------

const DECISIONS: [string, string, string][] = [
  ["confirm", "It's a real conflict", "confirmed"], ["outdated", "One is out of date", "outdated"],
  ["exception", "Both are valid", "exception"], ["misread", "The app misread it", "extraction error"], ["dismiss", "Dismiss", "dismissed"],
];
type Mode = "pages" | "words" | "facts" | "time";

function Detail({ f, prev, next }: { f: Finding; prev?: string; next?: string }) {
  const s = useStore();
  const [more, setMore] = useState<FindingDetail | null>(null);
  const [mode, setMode] = useState<Mode>("pages");
  const [note, setNote] = useState(f.note);
  const [error, setError] = useState("");
  const lit = useMemo(() => litFinding(f), [f]);
  const v = f.verified;
  const version = f.category === "duplicate document";
  const real = f.sources.filter((q) => q.stance !== "context" || version);

  /** Both originals, side by side, each scrolled to its own evidence. */
  const both = () => {
    const a = real[0];
    const b = real.find((q) => q.document !== a?.document);
    const pane = (q: Source): Pane => {
      const mine = lit.filter((l) => l.quote.document === q.document);
      return { doc: q.document, lit: mine, active: mine.findIndex((l) => l.quote === q), nonce: 0 };
    };
    if (a && b && window.innerWidth > 1100) s.openBoth(pane(a), pane(b));
    else if (lit.length && window.innerWidth > 900) s.open(lit, Math.max(0, f.sources.indexOf(a ?? f.sources[0])));
  };
  useEffect(() => {
    lastSeen = f.id;
    both();
    setMore(null);
    api.finding(f.id).then(setMore).catch(() => {});
  }, [f.id]);

  const decide = async (action: string) => {
    setError("");
    try {
      const d = await api.review(f.id, action, note);
      setMore(d);
      s.say(action === "reopen" ? "Opened again" : action === "note" ? "Note saved" : "Decision saved");
      await s.refresh();
    } catch (e) {
      setError((e as Error).message);
    }
  };
  const copy = async () => {
    const { id } = await api.copy(s.space.id);
    window.location.hash = `#/s/${id}/investigate`;
  };
  const decision = DECISIONS.find((d) => d[2] === f.review);

  return (
    <div className="scroll detail">
      <header className="panel-head">
        <button className="back" onClick={() => { s.single(); s.go("investigate"); }}><ArrowLeft size={16} />All findings</button>
        <button className="icon" disabled={!prev} onClick={() => s.go("investigate", prev)} title="Previous (K)" aria-label="Previous finding"><ArrowLeft size={16} /></button>
        <button className="icon" disabled={!next} onClick={() => s.go("investigate", next)} title="Next (J)" aria-label="Next finding"><ArrowRight size={16} /></button>
      </header>
      <div className="detail-head" data-severity={f.severity}><h2 className="detail-title">{f.title}</h2><Meta f={f} /></div>
      <p>{f.explanation}</p>
      {f.reopened && <p className="notice-line">{f.reopened}</p>}
      {v.controls && v.basis && (
        <p className="prevails"><Check size={16} /><span><b>{s.doc(v.controls)?.title ?? "One document"} prevails</b>, by the documents' own words: "{v.basis}"</span></p>
      )}

      <div className="switch" role="group" aria-label="How to compare">
        {([["pages", "Pages"], ["words", "Words"], ...(f.verification !== "computed" ? [["facts", "Facts"], ["time", "Dates"]] : [])] as [Mode, string][]).map(([k, n]) => (
          <button key={k} aria-pressed={mode === k} onClick={() => setMode(k)}>{n}</button>
        ))}
      </div>
      {mode === "pages" && (
        <>
          <ul className="sources">
            {f.sources.map((q, i) => (
              <li key={i} data-mark={lit[i].mark}>
                <button onClick={() => s.open(lit, i)}>
                  <b>{q.side}</b>
                  <span>{q.before.length > 110 ? q.before.slice(-110).replace(/^\S*\s/, "") : q.before} <mark data-mark={lit[i].mark}>{q.text}</mark> {q.after.length > 110 ? q.after.slice(0, 110).replace(/\s\S*$/, "") : q.after}</span>
                  <small>{q.filename}, page {q.page}{q.dated && `, ${day(q.dated)}`}</small>
                </button>
              </li>
            ))}
          </ul>
          {new Set(real.map((q) => q.document)).size > 1 && <button className="link wide-only" onClick={both}><Columns2 size={15} />Show both originals side by side</button>}
        </>
      )}
      {mode === "words" && (version ? <Versions a={f.sources[0]?.document} b={f.sources.find((q) => q.document !== f.sources[0].document)?.document} /> : <Words rows={real} />)}
      {mode === "facts" && <Facts rows={real} />}
      {mode === "time" && <Dates rows={real} />}

      {v.formula && <p className="sum"><span>{v.formula}</span> = <b>{Number(v.result).toLocaleString("en-US")}</b>, but the document says <b>{Number(v.stated).toLocaleString("en-US")}</b></p>}
      <dl className="why">
        {([["They agree on", v.agree], ["They differ on", v.differ], ["Parties, conditions and dates", v.scope], ["What would settle it", v.settle]] as [string, string | undefined][]).map(([k, t]) => t && <div key={k}><dt>{k}</dt><dd>{t}</dd></div>)}
        <div><dt>How it was checked</dt><dd>{CHECKED[f.verification]}{v.recomputed && `; ${v.recomputed}`}.</dd></div>
      </dl>

      {s.space.mine ? (
        <section className="decide">
          <h3>Your decision</h3>
          {decision ? <p>Marked: <b>{decision[1]}</b>. <button className="link" onClick={() => decide("reopen")}>Open it again</button></p>
            : <div className="decisions">{DECISIONS.map(([a, label]) => <button key={a} onClick={() => decide(a)}>{label}</button>)}</div>}
          <textarea value={note} onChange={(e) => setNote(e.target.value)} placeholder="Add a note for yourself or your lawyer" aria-label="Note" rows={2} maxLength={1000} />
          {note !== f.note && <button className="button" onClick={() => decide("note")}>Save note</button>}
          {error && <p className="error" role="alert">{error}</p>}
        </section>
      ) : (
        <section className="decide"><h3>This is a shared sample</h3><p>Make your own copy to mark findings as resolved, add notes or add documents.</p><button className="button" onClick={copy}>Make my own copy</button></section>
      )}
      {more && more.answers.length > 0 && <section><h3>Answers this affects</h3><ul className="linklist">{more.answers.map((a) => <li key={a.id}><button onClick={() => s.go("ask", a.id)}>{a.question}{a.after && <em data-kind="unsure">Found after this answer</em>}</button></li>)}</ul></section>}
      {more && more.related.length > 0 && <section><h3>Related findings</h3><ul className="linklist">{more.related.map((r) => <li key={r.id}><button onClick={() => s.go("investigate", r.id)}>{r.title}</button></li>)}</ul></section>}
      {more && more.history.length > 0 && (
        <section><h3>History</h3><ul className="history">{more.history.map((h) => <li key={h.id} data-undone={h.undone}>{new Date(h.created_at).toLocaleString([], { dateStyle: "medium", timeStyle: "short" })}: {h.action}{h.undone && " (undone)"}</li>)}</ul></section>
      )}
    </div>
  );
}

/** Two sentences compared word by word: shared words fade, changed words stand out. */
export function diffWords(a: string, b: string) {
  const [x, y] = [a.split(/\s+/).filter(Boolean), b.split(/\s+/).filter(Boolean)];
  const k = (w: string) => w.toLowerCase().replace(/^[^\w$]+|[^\w%]+$/g, "");
  const t = Array.from({ length: x.length + 1 }, () => new Array<number>(y.length + 1).fill(0));
  for (let i = x.length - 1; i >= 0; i--) for (let j = y.length - 1; j >= 0; j--) t[i][j] = k(x[i]) === k(y[j]) ? t[i + 1][j + 1] + 1 : Math.max(t[i + 1][j], t[i][j + 1]);
  const [l, r]: [{ w: string; same: boolean }[], { w: string; same: boolean }[]] = [[], []];
  let [i, j] = [0, 0];
  while (i < x.length || j < y.length) {
    if (i < x.length && j < y.length && k(x[i]) === k(y[j])) { l.push({ w: x[i++], same: true }); r.push({ w: y[j++], same: true }); }
    else if (j >= y.length || (i < x.length && t[i + 1][j] >= t[i][j + 1])) l.push({ w: x[i++], same: false });
    else r.push({ w: y[j++], same: false });
  }
  return [l, r];
}

function Words({ rows }: { rows: Source[] }) {
  const s = useStore();
  if (rows.length < 2) return <p className="small">There is only one passage here, so there is nothing to compare word by word.</p>;
  const full = (q: Source) => `${q.before} ${q.text} ${q.after}`;
  const [first, ...rest] = rows;
  return (
    <div className="words">
      {rest.map((q, n) => {
        const [l, r] = diffWords(full(first), full(q));
        return (
          <div key={n}>
            {([[first, l, "a"], [q, r, "b"]] as [Source, typeof l, string][]).map(([src, ws, side]) => (
              <button key={side} onClick={() => s.open([{ quote: src, mark: "active" }])} data-side={side}>
                <small>{src.filename}, page {src.page}</small>
                <p>{ws.map((w, i) => <span key={i} data-same={w.same}>{w.w} </span>)}</p>
              </button>
            ))}
          </div>
        );
      })}
    </div>
  );
}

function Versions({ a, b }: { a?: string; b?: string }) {
  const s = useStore();
  const [r, setR] = useState<{ likeness: number; changes: Change[] } | null>(null);
  useEffect(() => { if (a && b) api.compare(a, b).then(setR).catch(() => {}); }, [a, b]);
  if (!r) return <p className="working">Comparing the two versions</p>;
  if (!r.changes.length) return <p>Every word is the same in both files.</p>;
  return (
    <ul className="changes">
      {r.changes.map((c, i) => (
        <li key={i}><button onClick={() => {
          const p = (q: typeof c.a): Pane => ({ doc: q.document, lit: [{ quote: q, mark: "conflicting" }], active: 0, page: q.page ?? undefined, nonce: 0 });
          s.openBoth(p(c.a), p(c.b));
        }}><del>{c.a.text || "(nothing)"}</del><ins>{c.b.text || "(removed)"}</ins></button></li>
      ))}
    </ul>
  );
}

function Facts({ rows }: { rows: Source[] }) {
  const keys: [string, (q: Source) => string | null | undefined][] = [
    ["Document", (q) => q.title], ["About", (q) => q.claim?.subject], ["States", (q) => q.claim?.attribute], ["Value", (q) => q.claim?.value_text || q.side],
    ["Kind of rule", (q) => ({ must: "Obligation", may: "Permission", "must not": "Prohibition", is: "Fact" })[q.claim?.modality ?? ""]],
    ["Conditions", (q) => q.claim?.conditions], ["Exceptions", (q) => q.claim?.exceptions], ["Document date", (q) => q.dated],
    ["Applies from", (q) => q.claim?.effective_from], ["Applies until", (q) => q.claim?.effective_until],
  ];
  return (
    <div className="wide"><table className="facts"><tbody>
      {keys.map(([name, get]) => {
        const vals = rows.map((q) => get(q) || "");
        if (!vals.some(Boolean)) return null;
        const differs = new Set(vals.map((x) => x.toLowerCase())).size > 1;
        return <tr key={name} data-differs={differs && name !== "Document"}><th>{name}</th>{vals.map((x, i) => <td key={i}>{x || <small>not stated</small>}</td>)}</tr>;
      })}
    </tbody></table></div>
  );
}

function Dates({ rows }: { rows: Source[] }) {
  const s = useStore();
  const at = (q: Source) => q.claim?.effective_from || q.dated || "";
  return (
    <ol className="dates">
      {[...rows].sort((a, b) => at(a).localeCompare(at(b))).map((q, i) => (
        <li key={i} data-mark={q.stance}><button onClick={() => s.open([{ quote: q, mark: q.stance }])}><time>{at(q) || "No date"}</time><b>{q.side}</b><small>{q.title}{q.claim?.effective_until && `, until ${q.claim.effective_until}`}</small></button></li>
      ))}
    </ol>
  );
}
