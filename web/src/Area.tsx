import { ArrowLeft, Check, Copy, Download, FileSpreadsheet, GitCompareArrows, Languages, Lightbulb, ListCollapse, Search } from "lucide-react";
import { type ReactNode, useEffect, useState } from "react";
import { api, type BlockType, type RegionReply } from "./api";
import { Pick } from "./Pick";
import { type Task, useStore } from "./store";

const KIND: Record<BlockType, string> = { heading: "Heading", paragraph: "Paragraph", list: "List", table: "Table", figure: "Figure" };
const LANGUAGES = ["Spanish", "French", "German", "Hindi", "Portuguese", "Italian", "Chinese", "Japanese", "Arabic", "Telugu"];
type Format = "table" | "json" | "markdown";

const csv = (rows: string[][]) => rows.map((r) => r.map((c) => (/[",\n]/.test(c) ? `"${c.replace(/"/g, '""')}"` : c)).join(",")).join("\n");
const html = (rows: string[][]) => `<table>${rows.map((r, i) => `<tr>${r.map((c) => `<${i ? "td" : "th"}>${c.replace(/&/g, "&amp;").replace(/</g, "&lt;")}</${i ? "td" : "th"}>`).join("")}</tr>`).join("")}</table>`;
function records(rows: string[][]) {
  const [head, ...body] = rows;
  return body.map((r) => Object.fromEntries(head.map((h, i) => [h || `column_${i + 1}`, r[i] ?? ""])));
}
const money = (x: string) => (Number.isFinite(Number(x)) ? Number(x).toLocaleString("en-US") : x);
function save(name: string, body: BlobPart, type: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([body], { type }));
  a.download = name;
  a.click();
  window.setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

/** One part of a page: what it is, what it says, and what can be done with it. */
export function AreaPanel({ task }: { task: Task }) {
  const s = useStore();
  const area = task.region!;
  const key = `${area.document}:${area.page}:${area.rect.join()}`;
  const [snap, setSnap] = useState(true);
  const [r, setR] = useState<RegionReply | null>(null);
  const [first] = useState({ rect: area.rect, key });
  const [drawn, setDrawn] = useState(first);
  const [format, setFormat] = useState<Format>("table");
  const [busy, setBusy] = useState("");
  const [out, setOut] = useState<{ name: string; reply: RegionReply } | null>(null);
  const [error, setError] = useState("");
  const [language, setLanguage] = useState("Spanish");
  const doc = s.doc(area.document);

  // A new area from the page starts over. The tidied box this panel writes back does not.
  useEffect(() => {
    if (r?.rect && r.rect.join() === area.rect.join()) return;
    setDrawn({ rect: area.rect, key });
    setSnap(true);
  }, [key]);
  useEffect(() => {
    let gone = false;
    setOut(null);
    setError("");
    api.region(area.document, { page: area.page, rect: drawn.rect, action: "text", snap })
      .then((x) => {
        if (gone) return;
        setR(x);
        if (x.rect) s.setTask({ ...task, text: x.text ?? "", region: { ...area, rect: x.rect } });
      })
      .catch((e: Error) => !gone && setError(e.message));
    return () => { gone = true; };
  }, [drawn, snap]);

  const body = { page: area.page, rect: drawn.rect, snap };
  const act = async (action: string, name: string) => {
    setBusy(action);
    setError("");
    try {
      setOut({ name, reply: await api.region(area.document, { ...body, action, language }) });
      s.recount();
    } catch (e) { setError((e as Error).message); }
    setBusy("");
  };
  const copied = (ok: Promise<void>) => ok.then(() => s.say("Copied")).catch(() => s.say("The browser didn't allow copying"));
  const rows = r?.rows?.length ? r.rows : null;
  const copy = () => {
    if (!rows) return copied(navigator.clipboard.writeText(r?.text ?? ""));
    const text = format === "json" ? JSON.stringify(records(rows), null, 2) : format === "markdown" ? r!.markdown! : rows.map((x) => x.join("\t")).join("\n");
    // A table is copied as a real table, so it lands in cells when pasted into a spreadsheet or document.
    if (format === "table" && window.ClipboardItem) copied(navigator.clipboard.write([new ClipboardItem({
      "text/plain": new Blob([text], { type: "text/plain" }), "text/html": new Blob([html(rows)], { type: "text/html" }) })]));
    else copied(navigator.clipboard.writeText(text));
  };
  const excel = () => api.excel(area.document, body).then((b) => save("table.xlsx", b, b.type)).catch((e: Error) => setError(e.message));
  const kinds = r?.blocks?.length ? [...new Set(r.blocks)].map((k) => { const n = r.blocks!.filter((x) => x === k).length; return n > 1 ? `${n} ${KIND[k].toLowerCase()}s` : KIND[k]; }) : ["Area"];
  const action = (id: string, icon: ReactNode, name: string, run: () => void) => (
    <button disabled={Boolean(busy) || !r?.text} data-busy={busy === id} onClick={run}>{icon}<span>{name}</span></button>
  );

  return (
    <div className="scroll area">
      <header className="panel-head"><button className="back" onClick={() => s.setTask(null)}><ArrowLeft size={16} />Back</button></header>
      <div className="area-title">
        {kinds.map((k) => <em key={k} className="type" data-type={r?.blocks?.length === 1 || kinds.length === 1 ? r?.blocks?.[0] : undefined}>{k}</em>)}
        <small>{doc?.filename}, page {area.page}</small>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {!r && !error && <p className="working">Reading this area</p>}
      {r && (
        <>
          {rows ? (
            <div className="grid-box">
              <div className="grid-head">
                <div className="switch" role="group" aria-label="Format">{(["table", "json", "markdown"] as Format[]).map((f) => <button key={f} aria-pressed={format === f} onClick={() => setFormat(f)}>{f === "json" ? "JSON" : f === "table" ? "Table" : "Markdown"}</button>)}</div>
                <small>{rows.length} rows, {rows[0].length} columns</small>
              </div>
              {format === "table" ? (
                <div className="wide"><table className="grid">
                  <thead><tr>{rows[0].map((c, i) => <th key={i} data-number={r.numeric?.[i]}>{c}</th>)}</tr></thead>
                  <tbody>{rows.slice(1).map((x, i) => <tr key={i} data-total={/^\s*(grand\s+)?total\b/i.test(x.slice(0, 2).join(" "))}>{x.map((c, j) => <td key={j} data-number={r.numeric?.[j]}>{c}</td>)}</tr>)}</tbody>
                </table></div>
              ) : <pre className="code">{format === "json" ? JSON.stringify(records(rows), null, 2) : r.markdown}</pre>}
              {r.has_total && (r.sums?.length ? r.sums.map((x) => <p key={x.column} className="sum-bad">"{x.column}" says {money(x.stated)}, but the rows add up to {money(x.added)}.</p>)
                : <p className="sum-ok"><Check size={15} />The total matches its rows. Added up by code, not by a model.</p>)}
            </div>
          ) : r.text ? <blockquote className="area-text">{r.text}</blockquote> : <p className="nothing">There is no text here. It may be a picture.</p>}
          {r.from_picture && r.text && <p className="notice-line">Read from the picture with OCR, so check it against the page.</p>}
          <div className="area-out">
            <button className="button" onClick={copy} disabled={!r.text}><Copy size={15} />Copy</button>
            {rows && <button className="button quiet" onClick={() => save("table.csv", csv(rows), "text/csv")}><Download size={15} />CSV</button>}
            {rows && <button className="button quiet" onClick={excel}><FileSpreadsheet size={15} />Excel</button>}
            <label className="check" title="Off: only the words inside the box you drew"><input type="checkbox" checked={snap} onChange={(e) => setSnap(e.target.checked)} />Whole blocks</label>
          </div>

          <h3>Do something with it</h3>
          <div className="area-actions">
            {action("disagree", <GitCompareArrows size={16} />, "What disagrees with this?", () => s.setTask({ kind: "disagree", title: "What disagrees with this?", text: (r.text ?? "").slice(0, 1400), origin: r.span ?? undefined }))}
            {action("explain", <Lightbulb size={16} />, "Explain in plain words", () => act("explain", "In plain words"))}
            {action("summarise", <ListCollapse size={16} />, "Summarise", () => act("summarise", "Summary"))}
            {action("similar", <Search size={16} />, "Find similar passages", () => act("similar", "Similar passages"))}
            <div className="translate">
              {action("translate", <Languages size={16} />, "Translate to", () => act("translate", language))}
              <Pick className="lang-pick" label="Language" value={language} onChange={setLanguage} choices={LANGUAGES.map((l) => ({ value: l, label: l }))} />
            </div>
          </div>
          {busy && <p className="working" aria-live="polite">Working on it</p>}
          {out && (
            <section className="area-reply" aria-live="polite">
              <h3>{out.name}</h3>
              {out.reply.reply && <p>{out.reply.reply}</p>}
              {out.reply.items && (out.reply.items.length ? <ul className="sources">{out.reply.items.map((q, i) => <li key={i} data-mark="active"><button onClick={() => s.open([{ quote: q, mark: "active" }])}><b>{q.title}, page {q.page}</b><span>{q.text}</span></button></li>)}</ul> : <p>Nothing similar was found.</p>)}
            </section>
          )}
        </>
      )}
    </div>
  );
}
