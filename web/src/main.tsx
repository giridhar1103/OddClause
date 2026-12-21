import "@fontsource-variable/inter/opsz.css";
import "@fontsource-variable/jetbrains-mono";
import "@fontsource-variable/source-serif-4/wght.css";
import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { Accuracy } from "./Accuracy";
import { Home } from "./Home";
import { SpaceApp } from "./App";
import "./tokens.css";
import "./styles.css";
import "./app.css";
import "./pages.css";
import "./landing.css";
import "./screens.css";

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
  const [page, id, view, item] = useRoute();
  if (page === "s" && id) return <SpaceApp key={id} id={id} view={view ?? ""} item={item ?? ""} />;
  if (page === "accuracy") return <Accuracy />;
  return <Home />;
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
