import { X } from "lucide-react";
import { type ReactNode, useEffect, useRef, useState } from "react";
import { api } from "./api";
import { BRAND } from "./brand";

export function Logo() {
  return (
    <a className="logo" href="#/" aria-label={`${BRAND.name} home`}>
      <svg viewBox="0 0 32 32" aria-hidden="true">
        <rect className="back" x="8.5" y="8.5" width="21" height="21" rx="2.5" />
        <rect className="front" x="2.5" y="2.5" width="21" height="21" rx="2.5" />
        <path className="lines" d="M7.5 9.5h11M7.5 14h11" />
        <path className="odd" d="M10.5 18.5h11" />
      </svg>
      <span>{BRAND.name}</span>
    </a>
  );
}

/** Sections live on the front page, so from anywhere else go there first. */
function go(id: string) {
  const there = document.getElementById(id);
  if (there) return there.scrollIntoView({ behavior: "smooth" });
  window.location.hash = "#/";
  window.setTimeout(() => document.getElementById(id)?.scrollIntoView(), 700);
}

export function Header({ children, ruled }: { children?: ReactNode; ruled?: boolean }) {
  const [connect, setConnect] = useState(false);
  return (
    <header className={ruled ? "top ruled" : "top"}>
      <Logo />
      <nav>
        {[["who", "Who it's for"], ["how", "How it works"], ["features", "Features"]].map(([id, name]) => <button key={id} className="link wide-only" onClick={() => go(id)}>{name}</button>)}
        <a href="#/accuracy">Evaluation</a>
        <button className="link wide-only" onClick={() => setConnect(true)}>MCP</button>
      </nav>
      {children}
      {connect && <Connect onClose={() => setConnect(false)} />}
    </header>
  );
}

function Connect({ onClose }: { onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const [url, setUrl] = useState("");
  const [note, setNote] = useState("");
  useEffect(() => {
    ref.current?.showModal();
    api.mcp()
      .then((r) => setUrl(r.url))
      .catch((e: Error) => setNote(e.message));
  }, []);
  const copy = () =>
    navigator.clipboard
      .writeText(url)
      .then(() => setNote("Copied"))
      .catch(() => setNote("Select the address and copy it"));
  return (
    <dialog ref={ref} onClose={onClose} aria-labelledby="connect-title">
      <button className="icon close" onClick={() => ref.current?.close()} aria-label="Close">
        <X size={18} />
      </button>
      <h2 id="connect-title">Use your documents from another assistant</h2>
      <p>
        {BRAND.name} is also an MCP server. Add this address to Claude, Cursor or any MCP client and
        it can search your documents, read clauses and list every conflict with its sources.
      </p>
      <div className="copy">
        <input readOnly value={url || "Creating your address"} aria-label="MCP server address"
          onFocus={(e) => e.target.select()} />
        <button className="button" onClick={copy} disabled={!url}>
          Copy
        </button>
      </div>
      <p className="small" aria-live="polite">
        {note || "Anyone with this address can read the documents in this browser session, so keep it private."}
      </p>
    </dialog>
  );
}

export function Footer() {
  return (
    <footer className="foot">
      <p>
        {BRAND.name} explains what documents say. It is not a lawyer and this is not legal advice.
      </p>
      <p>
        Real sample contracts and comparison clauses come from{" "}
        <a href="https://www.atticusprojectai.org/cuad">CUAD</a> by The Atticus Project, CC BY 4.0.
        Built by <a href="https://giriworks.com">Giridhar</a>.
      </p>
    </footer>
  );
}
