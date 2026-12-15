import { X } from "lucide-react";
import { type ReactNode, useEffect, useRef, useState } from "react";
import { getMcpLink } from "./api";

export function Logo() {
  return (
    <a className="logo" href="#/" aria-label="ClauseLight home">
      Clause<mark>Light</mark>
    </a>
  );
}

export function Header({ children }: { children?: ReactNode }) {
  const [connect, setConnect] = useState(false);
  return (
    <header className="top">
      <Logo />
      {children ?? (
        <nav>
          <a href="#/accuracy">Accuracy</a>
          <button className="link" onClick={() => setConnect(true)}>
            Connect an assistant
          </button>
        </nav>
      )}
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
    getMcpLink()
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
      <h2 id="connect-title">Use your contracts from another assistant</h2>
      <p>
        ClauseLight is also an MCP server. Add this address to Claude, Cursor or any MCP client and
        it can search your uploaded contracts, read clauses and list key terms.
      </p>
      <div className="copy">
        <input readOnly value={url || "Creating your address"} aria-label="MCP server address"
          onFocus={(e) => e.target.select()} />
        <button className="button" onClick={copy} disabled={!url}>
          Copy
        </button>
      </div>
      <p className="small" aria-live="polite">
        {note || "Anyone with this address can read the contracts in this browser session, so keep it private."}
      </p>
    </dialog>
  );
}

export function Footer() {
  return (
    <footer className="foot">
      <p>
        ClauseLight explains what a contract says. It is not a lawyer and this is not legal advice.
      </p>
      <p>
        Sample contracts and comparison clauses come from{" "}
        <a href="https://www.atticusprojectai.org/cuad">CUAD</a> by The Atticus Project, CC BY 4.0.
        Built by <a href="https://giriworks.com">Giridhar</a>.
      </p>
    </footer>
  );
}
