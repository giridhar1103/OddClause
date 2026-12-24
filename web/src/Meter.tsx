import { useEffect, useRef, useState } from "react";
import type { Allowance } from "./api";

const left = (x: { used: number; limit: number }) => Math.max(0, x.limit - x.used);
/** What this visitor can still do today. */
export function Meter({ a, plain }: { a?: Allowance; plain?: boolean }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const away = (e: Event) => !ref.current?.contains(e.target as Node) && setOpen(false);
    window.addEventListener("pointerdown", away);
    return () => window.removeEventListener("pointerdown", away);
  }, [open]);
  if (!a) return null;
  const share = Math.max(a.tokens.used / a.tokens.limit, a.questions.used / a.questions.limit);
  const rows: [string, { used: number; limit: number }, string][] = [["Comparisons", a.analyses, "Uploading a set, or adding to one"], ["Questions and AI actions", a.questions, "Asking, checking, explaining, translating"], ["Model tokens", a.tokens, "Everything the LLM reads and writes for you"]];
  return (
    <div className="meter" ref={ref}>
      <button aria-expanded={open} onClick={() => setOpen(!open)} data-low={share > 0.8 || !left(a.questions)}>
        {!plain && <svg viewBox="0 0 20 20" width="16" height="16" aria-hidden><circle cx="10" cy="10" r="8" /><circle cx="10" cy="10" r="8" pathLength="100" strokeDasharray={`${Math.min(100, share * 100)} 100`} /></svg>}
        <span>{left(a.questions)}<i> of {a.questions.limit} actions</i> left</span>
      </button>
      {open && (
        <div className="meter-pop" role="dialog" aria-label="Today's allowance">
          <b>Today's allowance</b>
          {a.closed && <p className="error">The site has used its model budget for today. Samples still work.</p>}
          {rows.map(([name, x, note]) => (
            <div key={name}><span>{name}<small>{note}</small></span><em>{x.used.toLocaleString("en-US")} / {x.limit.toLocaleString("en-US")}</em><i><i style={{ width: `${Math.min(100, (x.used / x.limit) * 100)}%` }} /></i></div>
          ))}
          <p className="small">It resets at midnight UTC. Reading samples, searching, tables and exports cost nothing.</p>
        </div>
      )}
    </div>
  );
}
