import { Check, FileText, X } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { api, type Block, type Doc, type Pipeline, type Space, type StageName } from "./api";
import { Waiting } from "./Queue";
import { useStore } from "./store";
import { clearSending, useSending } from "./upload";

/** The pipeline as it is built: what each stage does and what it runs on. */
export const STAGES: { key: StageName; name: string; tech: string; does: string; count: (p: Pipeline) => string }[] = [
  { key: "parse", name: "Parse", tech: "PDFium, pdfplumber, Tesseract OCR", does: "Words with their exact position, headings, tables and scans", count: (p) => { const w = total(p, "parse", "words"); return `${num(p.parse!.n)} pages, ${num(w)} words`; } },
  { key: "chunk", name: "Chunk", tech: "Clause-aware splitter", does: "Splits at clauses, so no rule is cut in half", count: (p) => `${num(p.chunk!.n)} passages` },
  { key: "embed", name: "Embed", tech: "bge-small int8, ONNX Runtime, pgvector", does: "Each passage becomes a 384-dimension vector", count: (p) => `${num(p.embed!.n)} vectors` },
  { key: "extract", name: "Extract", tech: "Rules and parsers, no LLM", does: "Single statements with their amounts, dates and duties", count: (p) => `${num(p.extract!.n)} statements` },
  { key: "nli", name: "Screen", tech: "DeBERTa-v3 NLI, ONNX Runtime", does: "Scores which statements could contradict each other", count: (p) => `${num(total(p, "nli", "possible"))} pairs to ${num(p.nli!.kept ?? 0)}` },
  { key: "screen", name: "Align", tech: "LLM with structured output", does: "Puts statements on the same matter side by side", count: (p) => `${num(p.screen!.kept ?? 0)} possible conflicts` },
  { key: "check", name: "Verify", tech: "LLM judge, then checked by code", does: "Tries to disprove each conflict from the original text", count: (p) => `${num(p.check!.kept ?? 0)} of ${num(p.check!.n)} hold` },
];
export const num = (n: number) => Math.round(n).toLocaleString("en-US");
export const secs = (ms: number) => (ms < 950 ? `${Math.max(1, Math.round(ms))} ms` : `${(ms / 1000).toFixed(1)} s`);
const total = (p: Pipeline, stage: StageName, key: string) => (p[stage]?.detail ?? []).reduce((n, d) => n + Number(d?.[key] ?? 0), 0);
export const tokens = (p: Pipeline) => Object.values(p).reduce((n, x) => n + x.tokens_in + x.tokens_out, 0);

/** The stage being worked on: the first one with no record yet. A stage over several files stays open until all are read. */
function current(space: Space): number {
  const read = space.documents.every((d) => d.status === "ready" || d.status === "failed");
  if (!read) return Math.min(3, STAGES.filter((x) => space.pipeline[x.key]).length);
  if (!space.busy) return STAGES.length;
  if (!space.pipeline.nli) return 4;
  if (!space.pipeline.screen) return 5;
  return 6;
}

/** What is happening to the documents right now, drawn from the pipeline's own records. */
export function Run({ onClose }: { onClose: () => void }) {
  const s = useStore();
  const at = current(s.space);
  const p = s.space.pipeline;
  const sending = useSending();
  const ready = s.space.documents.filter((d) => d.status === "ready");
  const used = tokens(p);
  const free = STAGES.filter((x) => x.key !== "screen" && x.key !== "check").reduce((n, x) => n + (p[x.key]?.ms ?? 0), 0);
  return (
    <section className="run" aria-label="Processing">
      <header>
        <div>
          <h2>{s.space.queue ? "Waiting for a free spot" : at < 4 ? "Reading your documents" : at < STAGES.length ? "Comparing every statement" : "Done"}</h2>
          <p aria-live="polite">{sending && sending.set === s.space.id && sending.sent < sending.names.length && !sending.error ? `Uploading ${sending.sent + 1} of ${sending.names.length}: ${sending.names[sending.sent]}` : s.space.queue ? "Your files are uploaded and safe" : s.space.analysis_note.startsWith("The model did not") ? s.space.analysis_note : at < STAGES.length ? STAGES[at].does : "Every stage is finished"}</p>
        </div>
        {ready.length > 0 && <button className="button quiet" onClick={onClose}>Open the documents</button>}
      </header>
      {sending?.error && <p className="notice-line">{sending.error}<button className="icon" onClick={clearSending} aria-label="Dismiss"><X size={14} /></button></p>}
      <div className="run-body" data-waiting={Boolean(s.space.queue)}>
        {s.space.queue ? <Waiting q={s.space.queue} /> : <Reading docs={s.space.documents} comparing={at >= 4} />}
        <ol className="stages">
          {STAGES.map((x, i) => {
            const r = p[x.key];
            const done = i < at && Boolean(r);
            return (
              <li key={x.key} data-state={done ? "done" : i === at && !s.space.queue ? "now" : "next"}>
                <i>{done ? <Check size={12} strokeWidth={3} /> : i + 1}</i>
                <div><b>{x.name}</b><code>{x.tech}</code>{r && <span key={x.count(p)} className="tick">{x.count(p)}</span>}</div>
                <small>{r && (done || i === at) ? secs(r.ms) : ""}{r && r.tokens_in > 0 && <em>{num(r.tokens_in + r.tokens_out)} tokens</em>}</small>
              </li>
            );
          })}
        </ol>
      </div>
      <footer>
        <span><b>{num(used)}</b> LLM tokens so far</span><span><b>{secs(free)}</b> of local model time, free to run</span>
        <span><b>{s.space.findings.length}</b> {s.space.findings.length === 1 ? "finding" : "findings"}</span>
      </footer>
    </section>
  );
}

/** Pages of the set passing under a reader that marks the blocks it recognises. */
function Reading({ docs, comparing }: { docs: Doc[]; comparing: boolean }) {
  const ready = docs.filter((d) => d.status === "ready");
  const shots = useMemo(() => ready.flatMap((d) => Array.from({ length: Math.min(3, d.page_count) }, (_, i) => ({ d, page: i + 1 }))), [ready.map((d) => d.id).join()]);
  const [i, setI] = useState(0);
  useEffect(() => {
    if (shots.length < 2) return;
    const t = window.setInterval(() => setI((x) => x + 1), 3400);
    return () => window.clearInterval(t);
  }, [shots.length]);
  const shot = shots[i % Math.max(1, shots.length)];
  return (
    <div className="reading-stage" data-comparing={comparing}>
      <div className="sheet-wrap">
        {shot ? <Sheet key={`${shot.d.id}-${shot.page}`} id={shot.d.id} page={shot.page} /> : <div className="sheet blank"><i className="beam" /></div>}
      </div>
      <ul className="run-docs">
        {docs.map((d) => (
          <li key={d.id} data-on={shot?.d.id === d.id} data-state={d.status}>
            <FileText size={14} /><span>{d.filename}</span>
            <small>{d.status === "failed" ? "can't be read" : d.status === "ready" ? `${d.claims} statements` : d.status === "queued" ? "waiting" : d.stage.toLowerCase()}</small>
            {d.status !== "failed" && <i><i style={{ transform: `scaleX(${d.status === "ready" ? 1 : Math.max(0.04, d.progress)})` }} /></i>}
          </li>
        ))}
      </ul>
    </div>
  );
}

const LABEL: Record<Block["type"], string> = { heading: "Heading", paragraph: "Paragraph", list: "List", table: "Table", figure: "Figure" };
/** One page with a scanning line, and its real layout blocks appearing as the line passes them. */
export function Sheet({ id, page }: { id: string; page: number }) {
  const [blocks, setBlocks] = useState<Block[]>([]);
  useEffect(() => { let gone = false; api.words(id, page).then((d) => !gone && setBlocks(d.blocks)).catch(() => {}); return () => { gone = true; }; }, [id, page]);
  return (
    <div className="sheet">
      <img src={api.image(id, page, 800)} alt="" />
      {blocks.map((b, i) => (
        <span key={i} className="block" data-type={b.type} style={{ left: `${b.box[0] * 100 - 0.6}%`, top: `${b.box[1] * 100 - 0.2}%`, width: `${(b.box[2] - b.box[0]) * 100 + 1.2}%`, height: `${(b.box[3] - b.box[1]) * 100 + 0.4}%`, animationDelay: `${b.box[1] * 1900}ms` }}>
          <em>{LABEL[b.type]}</em>
        </span>
      ))}
      <i className="beam" />
    </div>
  );
}

/** The finished run, kept with the set: where the time and the tokens went. */
export function RunReport() {
  const s = useStore();
  const p = s.space.pipeline;
  const rows = STAGES.filter((x) => p[x.key]);
  const longest = Math.max(1, ...rows.map((x) => p[x.key]!.ms));
  const used = tokens(p);
  const possible = total(p, "nli", "possible");
  const funnel: [string, number][] = p.nli && p.screen ? [["Possible pairs", possible], ["Scored by the NLI model", p.nli.n], ["Flagged as suspicious", p.nli.kept ?? 0], ["Checked by the LLM judge", p.check?.n ?? 0], ["Held up", p.check?.kept ?? 0]] : [];
  if (!rows.length) return <div className="scroll"><header className="panel-head"><h2>Pipeline</h2></header><p className="nothing">This set was read before run records were kept.</p></div>;
  return (
    <div className="scroll">
      <header className="panel-head"><h2>Pipeline</h2></header>
      <p>Most of the work runs on small local models. The LLM only sees what they can't settle.</p>
      <dl className="tiles">
        <div><dt>LLM tokens</dt><dd>{num(used)}</dd></div>
        <div><dt>Pages</dt><dd>{num(p.parse?.n ?? 0)}</dd></div>
        <div><dt>Tokens per page</dt><dd>{num(used / Math.max(1, p.parse?.n ?? 1))}</dd></div>
      </dl>
      {funnel.length > 0 && (
        <><h3>From pairs to conflicts</h3>
          <ul className="funnel">{funnel.map(([name, n]) => <li key={name}><span>{name}</span><i><i style={{ width: `${Math.max(1.5, (Math.log10(n + 1) / Math.log10(possible + 1)) * 100)}%` }} /></i><b>{num(n)}</b></li>)}</ul>
          <p className="small">Bars are on a logarithmic scale.</p></>
      )}
      <h3>Every stage</h3>
      <ul className="spans">
        {rows.map((x) => { const r = p[x.key]!; return (
          <li key={x.key} data-llm={r.tokens_in > 0}>
            <div><b>{x.name}</b><small>{secs(r.ms)}</small></div>
            <i><i style={{ width: `${Math.max(1, (r.ms / longest) * 100)}%` }} /></i>
            <code>{x.tech}</code><span>{x.count(p)}{r.tokens_in > 0 && `. ${num(r.tokens_in)} tokens in, ${num(r.tokens_out)} out`}</span>
          </li>
        ); })}
      </ul>
      <p className="small">Times are added up over documents and parallel calls.</p>
    </div>
  );
}
