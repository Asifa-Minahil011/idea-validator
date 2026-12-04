import { createRoot } from "react-dom/client";
import App from "./App";
import { initApi } from "./api";
import "./styles.css";

initApi()
  .catch(() => undefined)
  .finally(() => createRoot(document.getElementById("root")!).render(<App />));
