import "@fontsource-variable/figtree";
import "@fontsource/courier-prime/400.css";
import "@fontsource/courier-prime/700.css";
import "@fontsource-variable/jetbrains-mono";
import { lazy, StrictMode, Suspense, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { Home } from "./Home";
import "./tokens.css";
import "./styles.css";
import "./app.css";
import "./pages.css";
import "./landing.css";
import "./screens.css";

// The front page is where most visits start, so it ships in the first file and paints at once. The app screens and the
// evaluation report load on demand.
const SpaceApp = lazy(() => import("./App").then((m) => ({ default: m.SpaceApp })));
const Accuracy = lazy(() => import("./Accuracy").then((m) => ({ default: m.Accuracy })));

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
  const wait = <div className="notice" aria-busy="true"><p className="opening"><i />Opening</p></div>;
  if (page === "s" && id) return <Suspense fallback={wait}><SpaceApp key={id} id={id} view={view ?? ""} item={item ?? ""} /></Suspense>;
  if (page === "accuracy") return <Suspense fallback={wait}><Accuracy /></Suspense>;
  return <Home />;
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
