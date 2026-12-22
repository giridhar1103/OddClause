import { Check, ChevronDown } from "lucide-react";
import { type KeyboardEvent, useEffect, useId, useRef, useState } from "react";

export interface Choice { value: string; label: string; hint?: string }

/** A small menu in place of a native select: same keyboard rules (arrows, Home, End, Enter, Escape, typing a letter). */
export function Pick({ label, value, choices, onChange, className = "" }: { label: string; value: string; choices: Choice[]; onChange: (v: string) => void; className?: string }) {
  const [open, setOpen] = useState(false);
  const [at, setAt] = useState(0);
  const id = useId();
  const box = useRef<HTMLDivElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const current = choices.find((c) => c.value === value) ?? choices[0];

  useEffect(() => {
    if (!open) return;
    setAt(Math.max(0, choices.findIndex((c) => c.value === value)));
    list.current?.focus();
    const away = (e: Event) => !box.current?.contains(e.target as Node) && setOpen(false);
    window.addEventListener("pointerdown", away);
    return () => window.removeEventListener("pointerdown", away);
  }, [open]);
  useEffect(() => { if (open) list.current?.children[at]?.scrollIntoView({ block: "nearest" }); }, [at, open]);

  const choose = (i: number) => {
    if (choices[i]) onChange(choices[i].value);
    setOpen(false);
    trigger.current?.focus();
  };
  const keys = (e: KeyboardEvent) => {
    const last = choices.length - 1;
    if (e.key === "ArrowDown") { e.preventDefault(); setAt(Math.min(last, at + 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setAt(Math.max(0, at - 1)); }
    else if (e.key === "Home") { e.preventDefault(); setAt(0); }
    else if (e.key === "End") { e.preventDefault(); setAt(last); }
    else if (e.key === "Enter" || e.key === " ") { e.preventDefault(); choose(at); }
    else if (e.key === "Escape") { e.preventDefault(); setOpen(false); trigger.current?.focus(); }
    else if (e.key === "Tab") setOpen(false);
    else if (e.key.length === 1) {
      const k = e.key.toLowerCase();
      const from = choices.findIndex((c, i) => i > at && c.label.toLowerCase().startsWith(k));
      const i = from >= 0 ? from : choices.findIndex((c) => c.label.toLowerCase().startsWith(k));
      if (i >= 0) setAt(i);
    }
  };
  return (
    <div className={`pick ${className}`} ref={box} data-set={value !== choices[0]?.value}>
      <button type="button" ref={trigger} aria-haspopup="listbox" aria-expanded={open} aria-label={`${label}: ${current?.label}`}
        onClick={() => setOpen(!open)} onKeyDown={(e) => { if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); setOpen(true); } }}>
        <small>{label}</small><span>{current?.label}</span><ChevronDown size={14} aria-hidden />
      </button>
      {open && (
        <ul role="listbox" ref={list} tabIndex={-1} aria-label={label} aria-activedescendant={`${id}-${at}`} onKeyDown={keys}>
          {choices.map((c, i) => (
            <li key={c.value} id={`${id}-${i}`} role="option" aria-selected={c.value === value} data-on={i === at}
              onPointerEnter={() => setAt(i)} onClick={() => choose(i)}>
              <span>{c.label}{c.hint && <small>{c.hint}</small>}</span>{c.value === value && <Check size={14} aria-hidden />}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
