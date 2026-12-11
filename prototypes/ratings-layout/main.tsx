import { createRoot } from "react-dom/client";
import { HashRouter, Navigate, Route, Routes } from "react-router-dom";
import { App } from "./App";
import "./style.css";

createRoot(document.getElementById("root")!).render(
  <HashRouter>
    <Routes>
      <Route path="/ratings/:section" element={<App />} />
      <Route
        path="*"
        element={<Navigate to="/ratings/overview?variant=A" replace />}
      />
    </Routes>
  </HashRouter>,
);
