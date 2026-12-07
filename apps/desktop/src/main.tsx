import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import Guard from "./Guard";
import "./styles.css";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    {location.hash.startsWith("#guard=") ? <Guard ai={decodeURIComponent(location.hash.slice(7))} /> : <App />}
  </React.StrictMode>,
);
