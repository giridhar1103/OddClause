import { useEffect, useRef } from "react";
import { type Contract, pageUrl, type Quote } from "./api";

export interface Focus {
  quotes: Quote[];
  active: number;
  nonce: number;
}

/** The contract itself, page by page, with the current evidence highlighted. */
export function Viewer({ doc, focus }: { doc: Contract; focus: Focus | null }) {
  const root = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!focus) return;
    const box = root.current;
    const target =
      box?.querySelector<HTMLElement>('[data-active="true"]') ??
      box?.querySelector<HTMLElement>(`[data-page="${focus.quotes[focus.active]?.page}"]`);
    if (!box || !target) return;
    const y = target.getBoundingClientRect().top - box.getBoundingClientRect().top + box.scrollTop;
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    box.scrollTo({ top: y - box.clientHeight * 0.3, behavior: calm ? "auto" : "smooth" });
  }, [focus]);

  return (
    <div className="viewer" ref={root} tabIndex={0} aria-label="Contract pages">
      {doc.pages.map((p) => (
        <figure key={p.number} data-page={p.number} style={{ aspectRatio: `${p.width} / ${p.height}` }}>
          <img
            src={pageUrl(doc.id, p.number)}
            loading="lazy"
            decoding="async"
            alt={`Page ${p.number} of ${doc.page_count}`}
          />
          {focus?.quotes.flatMap((q, i) =>
            q.boxes
              .filter((b) => b.page === p.number)
              .flatMap((b) =>
                b.rects.map(([x0, y0, x1, y1], j) => (
                  <span
                    key={`${focus.nonce}-${i}-${j}`}
                    className="hit"
                    data-active={q.page === focus.quotes[focus.active]?.page}
                    style={{
                      left: `${x0 * 100 - 0.3}%`,
                      top: `${y0 * 100 - 0.1}%`,
                      width: `${(x1 - x0) * 100 + 0.6}%`,
                      height: `${(y1 - y0) * 100 + 0.2}%`,
                      animationDelay: `${j * 70}ms`,
                    }}
                  />
                )),
              ),
          )}
          <figcaption>
            {p.number}
            {p.ocr && " (scanned)"}
          </figcaption>
        </figure>
      ))}
    </div>
  );
}
