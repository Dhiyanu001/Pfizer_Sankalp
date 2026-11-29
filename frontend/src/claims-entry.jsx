// Mounts the claims desk (copied unchanged from the source app) into this repo's page.
// public/index.html has <div id="claims-desk-root"> in its "Claims desk" tab; the styles are scoped to it.
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import ClaimsDesk from "./components/ClaimsDesk.jsx";
import "./claims-desk.css";

createRoot(document.getElementById("claims-desk-root")).render(
  <StrictMode>
    <ClaimsDesk />
  </StrictMode>,
);
