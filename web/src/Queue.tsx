import { useEffect, useRef, useState } from "react";
import type { Queue } from "./api";

const ordinal = (n: number) => `${n}${n % 100 >= 11 && n % 100 <= 13 ? "th" : ["th", "st", "nd", "rd"][n % 10] ?? "th"}`;

/** A rough wait, rounded the way a person would say it. */
function roughly(seconds: number): string {
  if (seconds < 60) return "less than a minute";
  const m = Math.round(seconds / 60);
  return m === 1 ? "about a minute" : `about ${m} minutes`;
}

/** Shown while sets that arrived earlier are still being worked on. The line moves only when the queue really moves:
 * the sheet at the front is being read, and when one finishes it slides out and the rest step forward. */
export function Waiting({ q, compact = false }: { q: Queue; compact?: boolean }) {
  const before = useRef(q.ahead);
  const since = useRef(Date.now());
  const [moved, setMoved] = useState(0);
  const [, tick] = useState(0);
  useEffect(() => {
    if (q.ahead < before.current) setMoved((n) => n + 1);
    if (q.ahead !== before.current) since.current = Date.now();
    before.current = q.ahead;
  }, [q.ahead]);
  useEffect(() => { const t = window.setInterval(() => tick((n) => n + 1), 5000); return () => window.clearInterval(t); }, []);
  // The estimate counts down between moves of the line. If the line has not moved for well over a usual set, say so.
  const still = (Date.now() - since.current) / 1000;
  const late = still > 2 * q.turn + 30;
  const shown = Math.min(q.ahead, 4);
  return (
    <div className="queue" data-compact={compact} role="status" aria-live="polite">
      <div className="queue-line" key={moved} data-moved={moved > 0} aria-hidden>
        {moved > 0 && <span className="q-sheet q-gone" />}
        {Array.from({ length: shown }, (_, i) => <span key={i} className="q-sheet" data-front={i === 0} style={{ ["--i" as string]: i }} />)}
        {q.ahead > shown && <span className="q-more">+{q.ahead - shown}</span>}
        <span className="q-sheet q-you"><b>You</b></span>
      </div>
      <h3>We're a little busy right now</h3>
      <p>
        You're {ordinal(q.ahead + 1)} in line. Files are compared in the order they arrive, so {q.ahead === 1 ? "one set" : `${q.ahead} sets`} uploaded
        just before yours {q.ahead === 1 ? "goes" : "go"} first. Yours will start the moment a spot opens.
      </p>
      <ul className="queue-facts">
        <li>{late ? "Taking longer than usual. Thank you for your patience" : `Expected wait: ${roughly(Math.max(0, q.estimate - still))}`}</li>
        {q.reading && <li>Your files are being read while you wait.</li>}
        <li>Your place is saved. No need to refresh.</li>
      </ul>
    </div>
  );
}

export const queueNote = (q: Queue) => `Waiting in line, ${q.ahead === 1 ? "one set" : `${q.ahead} sets`} ahead of yours`;
