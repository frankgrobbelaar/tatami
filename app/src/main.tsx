// Each theme's type (styles/tokens.css): Sumi's Hanken Grotesk and Fragment Mono, Igusa's DM Sans
// and DM Mono, Heri's Red Hat Text, Display and Mono. The variable faces carry every weight in one
// file; the monos come in the weights the themes use, in the latin subset.
import "@fontsource-variable/hanken-grotesk";
import "@fontsource/fragment-mono/latin-400.css";
import "@fontsource-variable/dm-sans";
import "@fontsource/dm-mono/latin-400.css";
import "@fontsource/dm-mono/latin-500.css";
import "@fontsource-variable/red-hat-text";
import "@fontsource-variable/red-hat-display";
import "@fontsource-variable/red-hat-mono";
import "./styles/global.css";

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./app";

const root = document.getElementById("root");
if (!root) throw new Error("index.html has no #root element.");

createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
