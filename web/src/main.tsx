import "@fontsource-variable/instrument-sans";
import "@fontsource/source-serif-4/400.css";
import "@fontsource/source-serif-4/600.css";
import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { Accuracy } from "./Accuracy";
import { Home } from "./Home";
import { Workspace } from "./Workspace";
import "./styles.css";

// Hash routes keep the app working under any path prefix.
function useRoute(): string[] {
  const read = () => window.location.hash.replace(/^#\/?/, "").split("/");
  const [route, setRoute] = useState(read);
  useEffect(() => {
    const on = () => {
      setRoute(read());
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return route;
}

function App() {
  const [page, id] = useRoute();
  if (page === "c" && id) return <Workspace key={id} id={id} />;
  if (page === "accuracy") return <Accuracy />;
  return <Home />;
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
