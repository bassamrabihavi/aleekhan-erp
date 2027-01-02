import "vazirmatn/Vazirmatn-Variable-font-face.css";
import "./styles/tokens.css";
import "./styles/base.css";
import "./styles/app.css";
import "./styles/phase02.css";
import "./styles/shell.css";
import "./styles/pages.css";
import "./styles/phase03.css";
import "./styles/phase03-fit.css";
import "./styles/phase03-shell.css";
import "./styles/phase04.css";
import "./styles/phase04-fit.css";
import "./styles/phase05.css";
import "./styles/phase05-shell.css";
import "./styles/phase05-fit.css";
import "./styles/phase06.css";
import "./styles/phase06-fit.css";
import "./styles/phase07.css";
import "./styles/phase07-fit.css";
import "./styles/phase08.css";
import "./styles/phase09.css";
import "./styles/phase09-fit.css";

import { QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { App } from "./App";
import { createQueryClient } from "./queryClient";

const root = document.getElementById("root");
if (!root) throw new Error("#root element missing in index.html");

createRoot(root).render(
  <StrictMode>
    <QueryClientProvider client={createQueryClient()}>
      <App />
    </QueryClientProvider>
  </StrictMode>,
);
