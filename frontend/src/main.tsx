import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import "./App.css";
import "./ui.css";
import { irPara } from "./nav";
import { registrarServiceWorker } from "./push";

registrarServiceWorker().catch(() => {}); // sem HTTPS o navegador não deixa: o app segue normal
// toque numa notificação com o app já aberto (ver public/sw.js)
navigator.serviceWorker?.addEventListener("message", (e) => {
  if (e.data?.tipo === "nitro-abrir") irPara(e.data.url);
});

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
