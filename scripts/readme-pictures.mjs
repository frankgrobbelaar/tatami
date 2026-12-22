// Shoots Tatami's screens as pictures (docs/development.md, "Taking the README's pictures again").
// A screens test draws each screen with Tatami's own components and made-up data and writes out its
// DOM (app/src/test/shots.ts); this wraps each with the UI's built CSS (its fonts too) in each of
// Tatami's six looks, its three themes dark and light, and shoots it in headless Edge.
//
//   node scripts/readme-pictures.mjs              # the README's pictures, into docs/readme/
//   node scripts/readme-pictures.mjs shrink jobs  # just these
//   node scripts/readme-pictures.mjs --screens app/src/test/pages-screens.test.tsx --out <folder>
//                                                 # a test's screens, in all six looks
//   node scripts/readme-pictures.mjs --screens <test> --out <folder> --theme heri --scheme light
//                                                 # in these looks only (each can be given again)
//
// The README's pictures come from app/src/test/readme-screens.test.tsx, in Sumi, each framed as the
// README shows it: the window with rounded corners, Sumi's edge and a soft shadow. The themes
// picture is one screen in all six looks, three across, dark above and light below.
//
// --no-build uses app/dist as it is; --keep keeps the pages it shot, and says where.
import { spawn, spawnSync } from "node:child_process";
import { cpSync, existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { isAbsolute, join, relative, resolve, sep } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const root = fileURLToPath(new URL("..", import.meta.url));
const app = join(root, "app");

/** Where the README's pictures are. */
const README = join(root, "docs", "readme");

/** The window as the boards draw it, and as the screens are drawn. */
export const SCREEN = { width: 1440, height: 960 };

/** Tatami's themes, Sumi the default first, as a page wears them: `data-theme` on `<html>`. */
export const THEMES = ["sumi", "igusa", "heri"];

/** Dark and light, as a page wears them: `color-scheme` on `<html>`. */
export const SCHEMES = ["dark", "light"];

/** Each theme's fonts, as Fontsource names them: for words, for numbers, and Heri's for headings.
 * Every screen has words, so their font must be there; not every screen has a number or a heading. */
export const FONTS = {
  sumi: { words: "Hanken Grotesk Variable", numbers: "Fragment Mono" },
  igusa: { words: "DM Sans Variable", numbers: "DM Mono" },
  heri: { words: "Red Hat Text Variable", headings: "Red Hat Display Variable", numbers: "Red Hat Mono Variable" },
};

/** The README's pictures wear Sumi, as Tatami's icon and downloads page do. */
export const README_THEME = "sumi";

/** The README's frame: the window scaled to 1216 across, 32 px in from each side, 24 from the
 * top and 48 from the foot, with room for its shadow. */
export const FRAME = { width: 1280, height: 883, window: { left: 32, top: 24, width: 1216, height: 811 }, radius: 14 };

/** Each theme's field edge, dark and light (app/src/styles/tokens.css): the edge round a window
 * shot in it. */
export const EDGES = {
  sumi: { dark: "#36322d", light: "#cbc9c1" },
  igusa: { dark: "#2e3931", light: "#c3cbb3" },
  heri: { dark: "#312f3d", light: "#c9c5d8" },
};

/** The README's frames wear Sumi's. */
const EDGE = EDGES[README_THEME];

/** The README's pictures, in the order it shows them, each from a screen readme-screens.test.tsx
 * draws: framed in Sumi's dark, or (`themes`) that screen in all six looks. One shown dark and
 * light at once would add `split`, the line between them: where it crosses the window's top, then
 * its foot (the screen's own pixels), chosen where it crosses no words, at least 6 px clear of
 * each. */
export const PICTURES = [
  { file: "shrink.png", screen: "shrink" },
  { file: "jobs.png", screen: "jobs" },
  { file: "card.png", screen: "card" },
  { file: "themes.png", screen: "shrink", themes: true },
  { file: "settings.png", screen: "settings" },
];

/** The themes picture: three across, each window 512 by 341 with its look's name under it, 20 apart
 * and 12 in from each side, on a see-through background. */
export const GRID = { width: 1600, height: 800, side: 12, top: 8, gap: 20, window: { width: 512, height: 341 }, label: 52, radius: 8 };

/** A theme's name as Tatami says it: "Sumi". */
export const titled = (theme) => `${theme.charAt(0).toUpperCase()}${theme.slice(1)}`;

/** Words as a sentence lists them: "sumi", "sumi and heri", "sumi, igusa or heri". */
export function inWords(words, last = "and") {
  return words.length < 2 ? words.join("") : `${words.slice(0, -1).join(", ")} ${last} ${words.at(-1)}`;
}

/** A screen's page or picture in one look: "jobs-heri-light". */
export const pageName = (screen, theme, scheme) => `${screen}-${theme}-${scheme}`;

/** A look's name under it in the themes picture: "Sumi, the default", "Igusa", "Heri, light". */
export function lookName(theme, scheme) {
  if (scheme === "light") return `${titled(theme)}, light`;
  return theme === README_THEME ? `${titled(theme)}, the default` : titled(theme);
}

/** The built CSS asks for its fonts at /assets/…, which a page opened from a file looks for at the
 * drive's root: beside the CSS is where they are. */
export function withFonts(css) {
  return css.replace(/url\((['"]?)\/assets\//g, "url($1");
}

/** A screen's DOM as a page in one look, its theme and scheme on `<html>`, with the built CSS. */
export function screenPage(body, css, theme, scheme) {
  return `<!doctype html>
<html lang="en" data-theme="${theme}" style="color-scheme: ${scheme}">
<head><meta charset="utf-8"><link rel="stylesheet" href="assets/${css}"></head>
<body>${body}</body>
</html>
`;
}

/** The light half of a split, as a CSS clip-path: right of the line from `top` across the
 * window's top to `bottom` across its foot (the screen's pixels). */
export function splitClip([top, bottom]) {
  const at = (x) => `${Number(((x / SCREEN.width) * 100).toFixed(3))}%`;
  return `polygon(${at(top)} 0, 100% 0, 100% 100%, ${at(bottom)} 100%)`;
}

/** The README's frame round a screen shot in dark, light or both: `dark` and `light` are the
 * shots' addresses (one may be null), `split` the line between them. */
export function framePage({ dark, light, split }) {
  const { window: box, radius } = FRAME;
  const layer = (src, scheme, clip) =>
    `<div class="layer"${clip ? ` style="clip-path: ${clip}"` : ""}><img src="${src}" alt=""><div class="edge" style="box-shadow: inset 0 0 0 1px ${EDGE[scheme]}"></div></div>`;
  const layers = [];
  if (dark) layers.push(layer(dark, "dark", null));
  if (light) layers.push(layer(light, "light", dark && split ? splitClip(split) : null));
  return `<!doctype html>
<html><head><meta charset="utf-8"><style>
html, body { margin: 0; background: transparent; }
.window { position: absolute; left: ${box.left}px; top: ${box.top}px; width: ${box.width}px; height: ${box.height}px;
  border-radius: ${radius}px; overflow: hidden;
  box-shadow: 0 10px 32px rgb(0 0 0 / 0.3), 0 1px 4px rgb(0 0 0 / 0.2); }
.layer, .layer img, .edge { position: absolute; inset: 0; width: 100%; height: 100%; }
.edge { border-radius: ${radius}px; }
</style></head>
<body><div class="window">${layers.join("")}</div></body></html>
`;
}

/** The themes picture's page: one screen in all six looks, `shots` each one's address by theme and
 * scheme ("heri-light"), three across in the themes' order, dark above and light below, with the
 * built CSS for the names' type (Sumi's, as it's the page's own). */
export function themesPage(shots, css) {
  const { window: box, side, top, gap, label, radius } = GRID;
  const looks = SCHEMES.flatMap((scheme, row) => THEMES.map((theme, column) => ({ theme, scheme, row, column })));
  const figures = looks.map(({ theme, scheme, row, column }) => {
    const left = side + column * (box.width + gap);
    const down = top + row * (box.height + label);
    const edge = `box-shadow: inset 0 0 0 1px ${EDGES[theme][scheme]}`;
    return `<figure style="left: ${left}px; top: ${down}px"><div class="window"><img src="${shots[`${theme}-${scheme}`]}" alt=""><div class="edge" style="${edge}"></div></div><figcaption>${lookName(theme, scheme)}</figcaption></figure>`;
  });
  return `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><link rel="stylesheet" href="assets/${css}"><style>
html, body { margin: 0; background: transparent; }
figure { position: absolute; margin: 0; width: ${box.width}px; }
.window { position: relative; width: ${box.width}px; height: ${box.height}px; border-radius: ${radius}px; overflow: hidden;
  box-shadow: 0 4px 16px rgb(0 0 0 / 0.25), 0 1px 3px rgb(0 0 0 / 0.2); }
.window img, .edge { position: absolute; inset: 0; width: 100%; height: 100%; }
.edge { border-radius: ${radius}px; }
figcaption { margin: 14px 0 0 2px; font: 500 17px/1.2 var(--font-sans); color: #868b93; }
</style></head>
<body>${figures.join("")}</body></html>
`;
}

/** Elements a screen's stand-in told a size (data-shot-box) that Edge lays out otherwise: the
 * sizes to tell them next time, or null when every one was right. */
export function boxesToRetake(measured) {
  const wrong = measured.some(({ told, width, height }) => {
    const [w, h] = told.split("x").map(Number);
    return Math.abs(w - width) > 1 || Math.abs(h - height) > 1;
  });
  if (!wrong) return null;
  // One watched and gone before the screen was written stays a guess (null), as it was.
  const sizes = Array.from({ length: Math.max(...measured.map(({ at }) => at)) + 1 }, () => null);
  for (const { at, width, height } of measured) sizes[at] = { width, height };
  return sizes;
}

/** A theme named on the command line (--theme), or a stop that says which there are. */
export function themeNamed(given) {
  if (!THEMES.includes(given)) throw new Error(`There's no theme called ${given}: --theme is ${inWords(THEMES, "or")}.`);
  return given;
}

/** A scheme named on the command line (--scheme), or a stop that says which there are. */
export function schemeNamed(given) {
  if (!SCHEMES.includes(given)) throw new Error(`There's no scheme called ${given}: --scheme is ${inWords(SCHEMES, "or")}.`);
  return given;
}

/** The looks asked for, in their own order and once each; every one when none was named. */
export const narrowed = (named, every) => (named.length ? every.filter((each) => named.includes(each)) : every);

/** Whether a folder is docs/readme/ or inside it. */
function inReadme(folder) {
  const path = relative(README, resolve(folder));
  return !isAbsolute(path) && path !== ".." && !path.startsWith(`..${sep}`);
}

/** What was asked for on the command line. A test's screens go only where --out says, never into
 * docs/readme/, the README's own pictures. */
export function parseArgs(args) {
  const asked = { names: [], screens: null, out: null, themes: [], schemes: [], build: true, keep: false };
  const value = (at) => {
    const given = args[at + 1];
    if (given === undefined || given.startsWith("--")) throw new Error(`${args[at]} needs a value.`);
    return given;
  };
  for (let at = 0; at < args.length; at++) {
    const arg = args[at];
    if (arg === "--screens") asked.screens = value(at++);
    else if (arg === "--out") asked.out = value(at++);
    else if (arg === "--theme") asked.themes.push(themeNamed(value(at++)));
    else if (arg === "--scheme") asked.schemes.push(schemeNamed(value(at++)));
    else if (arg === "--no-build") asked.build = false;
    else if (arg === "--keep") asked.keep = true;
    else if (arg.startsWith("--")) throw new Error(`readme-pictures doesn't know ${arg}.`);
    else asked.names.push(arg.replace(/\.png$/, ""));
  }
  if (asked.screens) {
    if (asked.names.length) throw new Error("Name pictures, or --screens, not both.");
    if (!asked.out) throw new Error("--screens needs --out: a test's screens aren't the README's.");
    if (inReadme(asked.out)) throw new Error("A test's screens never go into docs/readme/, the README's own pictures: give --out another folder.");
  } else {
    if (asked.themes.length || asked.schemes.length)
      throw new Error("--theme and --scheme narrow a test's screens (--screens): the README's pictures wear Sumi.");
    for (const name of asked.names)
      if (!PICTURES.some((each) => each.file === `${name}.png`))
        throw new Error(`The README has no picture called ${name}: ${PICTURES.map((each) => each.file).join(", ")}.`);
  }
  asked.themes = narrowed(asked.themes, THEMES);
  asked.schemes = narrowed(asked.schemes, SCHEMES);
  return asked;
}

/** What a font check found (`found`: each font of Windows' that drew words in the page's own
 * fonts' place, with an example of them), as a sentence; null when there are none. */
export function strayFonts(name, theme, found) {
  if (!found.length) return null;
  const said = found.map(({ font, words }) => `${font} ("${words}")`).join(", ");
  const own = Object.values(FONTS[theme]);
  return `${name} has words in ${said}, not ${titled(theme)}'s own fonts: a character ${inWords(own, "or")} hasn't got, as Tatami bundles them?`;
}

// Running it: the UI built, the screens drawn, Edge.

/** A command run as a line of the shell, as pnpm wants on Windows; what it said, or a stop. None
 * takes ten minutes. */
export function run(line, options = {}) {
  const done = spawnSync(line, { stdio: "pipe", encoding: "utf8", shell: true, timeout: 600_000, ...options });
  if (done.status !== 0) {
    process.stderr.write(`${done.stdout ?? ""}${done.stderr ?? ""}`);
    throw new Error(done.error ? `${line} didn't finish: ${done.error.message}` : `${line} failed.`);
  }
  return done.stdout;
}

/** The screens written in a folder, by name. */
const drawnIn = (folder) =>
  readdirSync(folder)
    .filter((name) => name.endsWith(".html"))
    .map((name) => name.replace(/\.html$/, ""));

/** The screens the tests draw (one test file, or several in one run), written to `into`. */
function drawScreens(tests, into) {
  const files = [tests].flat();
  const said = run(`pnpm exec vitest run ${files.map((test) => `"${test}"`).join(" ")}`, {
    cwd: app,
    env: { ...process.env, TATAMI_SHOTS: into },
  });
  const written = drawnIn(into);
  if (!written.length) {
    process.stdout.write(said);
    throw new Error(`${files.join(", ")} drew no screens: does it call dump() from src/test/shots.ts?`);
  }
  return written;
}

/** The UI's built CSS, by name, after building it unless `build` is false: a stop when there's
 * none. */
export function builtCss(build) {
  if (build) {
    console.log("Building the UI for its CSS and fonts…");
    run("pnpm build", { cwd: app });
  }
  const dist = join(app, "dist", "assets");
  const css = existsSync(dist) && readdirSync(dist).find((name) => name.endsWith(".css"));
  if (!css) throw new Error("app/dist has no CSS: build the UI first (cd app; pnpm build).");
  return css;
}

/** A folder to open screens from: the built CSS (its fonts beside it) in `assets`. */
export function makeSite(site, css) {
  const dist = join(app, "dist", "assets");
  cpSync(dist, join(site, "assets"), { recursive: true });
  writeFileSync(join(site, "assets", css), withFonts(readFileSync(join(dist, css), "utf8")));
}

/**
 * Draws the tests' screens for one theme into `screens` and writes each as a page in `site`, in
 * that theme and each of `schemes`; then measures the stages' space where Edge lays them out at
 * `size`, in the theme's own type, and draws the screens again with it till every one is told what
 * it has. `from` is a folder another theme's screens were drawn and settled in: they're taken as
 * they are when they measure right in this theme too, and drawn again only when it lays a stage out
 * otherwise. `draw` draws them: vitest, unless a test stands in for it. The screens' names.
 */
export async function drawSettled({ tests, screens, site, css, tab, theme, schemes = SCHEMES, size = SCREEN, from = null, draw = drawScreens }) {
  mkdirSync(screens, { recursive: true });
  const pagesFor = (names) => {
    for (const name of names)
      for (const scheme of schemes)
        writeFileSync(join(site, `${pageName(name, theme, scheme)}.html`), screenPage(readFileSync(join(screens, `${name}.html`), "utf8"), css, theme, scheme));
  };
  let names;
  if (from) {
    cpSync(from, screens, { recursive: true });
    names = drawnIn(screens);
  } else names = draw(tests, screens);
  pagesFor(names);
  for (let take = 1; ; take++) {
    const kept = join(screens, "boxes.json");
    const boxes = existsSync(kept) ? JSON.parse(readFileSync(kept, "utf8")) : {};
    let again = false;
    for (const name of names) {
      await tab.open(join(site, `${pageName(name, theme, schemes[0])}.html`), { ...size, scheme: schemes[0] });
      const sizes = boxesToRetake(await tab.measure());
      if (sizes) {
        boxes[name] = sizes;
        again = true;
      }
    }
    if (!again) return names;
    if (take === 3) throw new Error(`The screens' stages still measure differently in ${titled(theme)} after three takes.`);
    writeFileSync(kept, JSON.stringify(boxes, null, 1));
    console.log(`Drawing the screens again for ${titled(theme)}, with their stages' space as Edge lays them out…`);
    names = draw(tests, screens);
    pagesFor(names);
  }
}

/** Where Edge is: TATAMI_EDGE, or where Windows puts it; a stop when it isn't there. */
export function edgePath() {
  const places = [
    process.env.TATAMI_EDGE,
    join(process.env["ProgramFiles(x86)"] ?? "C:\\Program Files (x86)", "Microsoft", "Edge", "Application", "msedge.exe"),
    join(process.env.ProgramFiles ?? "C:\\Program Files", "Microsoft", "Edge", "Application", "msedge.exe"),
    join(process.env.LOCALAPPDATA ?? "", "Microsoft", "Edge", "Application", "msedge.exe"),
  ];
  const found = places.find((place) => place && existsSync(place));
  if (!found) throw new Error("Microsoft Edge isn't where Windows puts it: say where with TATAMI_EDGE.");
  return found;
}

const pause = (ms) => new Promise((done) => setTimeout(done, ms));

/** How Edge is started: headless, on the processor alone, its words in plain greys (not the
 * coloured edges a screen's subpixels want, which show at other zooms), in a throwaway profile kept
 * to itself. Without the last switches a fresh profile signs in to the Windows account's Microsoft
 * account by itself, syncs it, and loads its extensions and their welcome tabs. */
export const EDGE_SWITCHES = [
  "--headless=new",
  "--disable-gpu",
  "--disable-lcd-text",
  "--hide-scrollbars",
  "--mute-audio",
  "--no-first-run",
  "--no-default-browser-check",
  "--disable-features=msImplicitSignin",
  "--disable-sync",
  "--disable-extensions",
  "--disable-component-extensions-with-background-pages",
  "--disable-background-networking",
  "--disable-component-update",
  "--disable-default-apps",
];

/** Headless Edge, driven over its DevTools protocol, its profile and its own temporary files in
 * `folder`, all of it gone with the folder. */
export async function openEdge(folder) {
  const profile = join(folder, "profile");
  const temporary = join(folder, "temp");
  mkdirSync(temporary, { recursive: true });
  const child = spawn(
    edgePath(),
    [...EDGE_SWITCHES, "--remote-debugging-port=0", `--user-data-dir=${profile}`, "about:blank"],
    { stdio: "ignore", env: { ...process.env, TEMP: temporary, TMP: temporary } },
  );
  let gone = null; // why Edge isn't running any more
  child.once("error", (problem) => (gone ??= `Edge didn't start: ${problem.message}`));
  child.once("exit", () => (gone ??= "Edge closed."));
  const told = join(profile, "DevToolsActivePort");
  let socket;
  try {
    let lines = [];
    for (let waited = 0; lines.length < 2; waited += 100) {
      if (gone) throw new Error(gone);
      if (waited > 30_000) throw new Error("Edge didn't start in 30 s.");
      await pause(100);
      try {
        lines = readFileSync(told, "utf8").trim().split(/\r?\n/);
      } catch {
        // not written yet, or Edge is writing it now: look again
      }
    }
    socket = new WebSocket(`ws://127.0.0.1:${lines[0]}${lines[1]}`);
    await new Promise((open, fail) => {
      socket.onopen = open;
      socket.onerror = () => fail(new Error("Couldn't reach Edge's DevTools."));
    });
  } catch (problem) {
    child.kill(); // a half-started Edge isn't left running
    throw problem;
  }
  const waiting = new Map();
  let last = 0;
  socket.onmessage = ({ data }) => {
    const message = JSON.parse(data);
    const answer = waiting.get(message.id);
    if (!answer) return;
    waiting.delete(message.id);
    if (message.error) answer.fail(new Error(`${answer.method}: ${message.error.message}`));
    else answer.done(message.result);
  };
  // Edge gone, nothing it was asked will be answered.
  socket.onclose = () => {
    for (const answer of waiting.values()) answer.fail(new Error(`${gone ?? "Edge closed."} (${answer.method})`));
    waiting.clear();
  };
  const send = (method, params = {}, sessionId = undefined) =>
    new Promise((done, fail) => {
      const id = ++last;
      const late = setTimeout(() => {
        waiting.delete(id);
        fail(new Error(`Edge didn't answer ${method} in a minute.`));
      }, 60_000);
      const answer = {
        done: (result) => (clearTimeout(late), done(result)),
        fail: (problem) => (clearTimeout(late), fail(problem)),
        method,
      };
      waiting.set(id, answer);
      try {
        socket.send(JSON.stringify({ id, method, params, sessionId }));
      } catch (problem) {
        waiting.delete(id);
        answer.fail(problem);
      }
    });
  return {
    send,
    async close() {
      // Asked to close, Edge closes its helpers too and lets go of its folder; killed, it may not.
      const exited = new Promise((done) => (gone ? done() : child.once("exit", done)));
      await Promise.race([send("Browser.close").catch(() => {}), pause(3000)]);
      await Promise.race([exited, pause(3000)]);
      socket.close();
      child.kill();
      await pause(500);
      // The switches keep the profile signed out; should an Edge to come sign it in anyway, say so.
      try {
        const kept = join(profile, "Default", "Preferences");
        if (existsSync(kept) && JSON.parse(readFileSync(kept, "utf8")).account_info?.length)
          console.warn("Edge signed its throwaway profile in to an account: see EDGE_SWITCHES.");
      } catch {
        // a profile Edge left half written says nothing either way
      }
    },
  };
}

// Waits for a page to be whole: loaded, its fonts and pictures in, and what the screen asks to be
// seen (data-shot-top) scrolled to the top of its column unless the page is to stay at its top
// (`rest`); says which fonts it has.
const ready = (rest) => `(async () => {
  while (document.readyState !== "complete") await new Promise((done) => setTimeout(done, 20));
  await document.fonts.ready;
  await Promise.all([...document.images].map((image) => image.decode().catch(() => {})));
  if (!${rest}) for (const seen of document.querySelectorAll("[data-shot-top]")) seen.scrollIntoView({ block: "start" });
  await new Promise((done) => setTimeout(done, 50));
  return [...new Set([...document.fonts].filter((face) => face.status === "loaded").map((face) => face.family))];
})()`;

// What each element the screen's stand-in told a size is laid out at in Edge.
const MEASURE = `[...document.querySelectorAll("[data-shot-box]")].map((element) => {
  const style = getComputedStyle(element);
  const across = Number.parseFloat(style.paddingLeft) + Number.parseFloat(style.paddingRight);
  const down = Number.parseFloat(style.paddingTop) + Number.parseFloat(style.paddingBottom);
  return { at: Number(element.dataset.shotBox), told: element.dataset.shotSize,
    width: Math.round(element.clientWidth - across), height: Math.round(element.clientHeight - down) };
})`;

/** A tab in Edge: open a page at a size, measure it, check its fonts, shoot it; or run a script in
 * it, or press a key on it. */
export async function newTab(edge) {
  const { targetId } = await edge.send("Target.createTarget", { url: "about:blank" });
  const { sessionId } = await edge.send("Target.attachToTarget", { targetId, flatten: true });
  const send = (method, params) => edge.send(method, params, sessionId);
  const evaluate = async (expression) => {
    const { result, exceptionDetails } = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
    if (exceptionDetails) throw new Error(exceptionDetails.exception?.description ?? exceptionDetails.text);
    return result.value;
  };
  await send("Page.enable");
  await send("DOM.enable");
  await send("CSS.enable");
  // In front, and focused, as a window being looked at is.
  await send("Page.bringToFront");
  await send("Emulation.setFocusEmulationEnabled", { enabled: true });
  // Tatami's own way with Windows' animation effects off: nothing moves, so nothing is caught midway.
  await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
  await send("Emulation.setDefaultBackgroundColorOverride", { color: { r: 0, g: 0, b: 0, a: 0 } });
  return {
    async open(path, { width, height, scale = 1, scheme = null, rest = false }) {
      await send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: scale, mobile: false });
      if (scheme) await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }, { name: "prefers-color-scheme", value: scheme }] });
      const url = pathToFileURL(path).href;
      await send("Page.navigate", { url });
      for (let waited = 0; (await evaluate("location.href")) !== url; waited += 50) {
        if (waited > 10_000) throw new Error(`Edge didn't open ${path}.`);
        await pause(50);
      }
      return evaluate(ready(rest));
    },
    measure: () => evaluate(MEASURE),
    evaluate,
    /** A key pressed and let go, as the keyboard sends it ("Tab"). */
    async press(key, code = key, keyCode = 9) {
      for (const type of ["keyDown", "keyUp"]) await send("Input.dispatchKeyEvent", { type, key, code, windowsVirtualKeyCode: keyCode });
    },
    /** Every font of Windows' that draws words in the page's own fonts' place, with an example. */
    async strays() {
      const { root } = await send("DOM.getDocument", { depth: -1 });
      const holders = [];
      const walk = (node) => {
        if (node.nodeType === 1 && node.children?.some((kid) => kid.nodeType === 3 && kid.nodeValue.trim())) holders.push(node);
        for (const kid of node.children ?? []) walk(kid);
      };
      walk(root);
      const found = new Map();
      for (const holder of holders) {
        const { fonts } = await send("CSS.getPlatformFontsForNode", { nodeId: holder.nodeId });
        const words = holder.children.filter((kid) => kid.nodeType === 3).map((kid) => kid.nodeValue).join("").trim();
        for (const font of fonts)
          if (!font.isCustomFont && font.glyphCount > 0 && !found.has(font.familyName)) found.set(font.familyName, words.slice(0, 40));
      }
      return [...found].map(([font, words]) => ({ font, words }));
    },
    /** The page as it shows, or a part of it (`clip`: x, y, width, height and a scale). */
    async shoot(clip = null) {
      const { data } = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: false, ...(clip ? { clip } : {}) });
      return Buffer.from(data, "base64");
    },
  };
}

/** The theme's font for words loaded, and every word in the page's own fonts, or a clear stop (for
 * a test's screens, words in one of Windows' fonts are a warning): a screen without its theme's
 * font isn't Tatami's. */
async function checkFonts(page, theme, loaded, tab, strict) {
  const words = FONTS[theme].words;
  if (!loaded.includes(words))
    throw new Error(`${page} was drawn without ${words}, ${titled(theme)}'s font for words (it had ${loaded.join(", ") || "no fonts"}).`);
  const stray = strayFonts(page, theme, await tab.strays());
  if (stray && strict) throw new Error(stray);
  if (stray) console.warn(stray);
}

async function main() {
  const asked = parseArgs(process.argv.slice(2));
  const readme = !asked.screens;
  // Vitest runs in app/, so a test named from the repo's root loses its "app/".
  const test = (asked.screens ?? "src/test/readme-screens.test.tsx").replace(/^app[\\/]/, "");
  const out = resolve(asked.out ?? README);
  const pictures = readme ? PICTURES.filter((each) => !asked.names.length || asked.names.includes(each.file.replace(/\.png$/, ""))) : [];

  const css = builtCss(asked.build);
  const work = mkdtempSync(join(tmpdir(), "tatami-pictures-"));
  let edge = null;
  try {
    const site = join(work, "site");
    makeSite(site, css);
    edge = await openEdge(join(work, "edge"));
    const tab = await newTab(edge);
    console.log(`Drawing the screens (${test})…`);

    if (!readme) {
      // Each theme starts from the screens the theme before it settled, and draws them again only
      // when it lays a stage out otherwise.
      let from = null;
      for (const theme of asked.themes) {
        const screens = join(work, "screens", theme);
        const names = await drawSettled({ tests: test, screens, site, css, tab, theme, schemes: asked.schemes, from });
        from = screens;
        mkdirSync(out, { recursive: true });
        for (const name of names)
          for (const scheme of asked.schemes) {
            const page = pageName(name, theme, scheme);
            await checkFonts(page, theme, await tab.open(join(site, `${page}.html`), { ...SCREEN, scheme }), tab, false);
            writeFileSync(join(out, `${page}.png`), await tab.shoot());
            console.log(`  ${page}.png`);
          }
      }
      return;
    }

    // The README's pictures, in Sumi: each screen at twice its size, which the frame then draws at
    // the README's, smoothly.
    const settled = { [README_THEME]: join(work, "screens", README_THEME) };
    const names = await drawSettled({ tests: test, screens: settled[README_THEME], site, css, tab, theme: README_THEME });
    mkdirSync(out, { recursive: true });
    const shot = async (name, scheme) => {
      const page = pageName(name, README_THEME, scheme);
      const file = join(site, `${page}@2x.png`);
      if (!existsSync(file)) {
        if (!names.includes(name)) throw new Error(`The screens test drew no screen called ${name}.`);
        await checkFonts(page, README_THEME, await tab.open(join(site, `${page}.html`), { ...SCREEN, scale: 2, scheme }), tab, true);
        writeFileSync(file, await tab.shoot());
      }
      return pathToFileURL(file).href;
    };
    // The themes picture: the other themes settled (each from the one before it) the first time
    // it's asked for, then the screen shot in each look at its own size, which the grid draws small.
    const inEveryLook = async (name) => {
      if (!names.includes(name)) throw new Error(`The screens test drew no screen called ${name}.`);
      for (const [at, theme] of THEMES.entries())
        if (!settled[theme]) {
          settled[theme] = join(work, "screens", theme);
          await drawSettled({ tests: test, screens: settled[theme], site, css, tab, theme, from: settled[THEMES[at - 1]] });
        }
      const shots = {};
      for (const theme of THEMES)
        for (const scheme of SCHEMES) {
          const page = pageName(name, theme, scheme);
          await checkFonts(page, theme, await tab.open(join(site, `${page}.html`), { ...SCREEN, scheme }), tab, true);
          const file = join(site, `${page}.png`);
          writeFileSync(file, await tab.shoot());
          shots[`${theme}-${scheme}`] = pathToFileURL(file).href;
        }
      return shots;
    };
    for (const picture of pictures) {
      if (picture.themes) {
        const grid = join(site, `grid-${picture.file.replace(/\.png$/, "")}.html`);
        writeFileSync(grid, themesPage(await inEveryLook(picture.screen), css));
        await tab.open(grid, { width: GRID.width, height: GRID.height });
        writeFileSync(join(out, picture.file), await tab.shoot());
        console.log(`  ${picture.file}`);
        continue;
      }
      const dark = await shot(picture.screen, "dark");
      const light = picture.split ? await shot(picture.screen, "light") : null;
      const frame = join(site, `frame-${picture.file.replace(/\.png$/, "")}.html`);
      writeFileSync(frame, framePage({ dark, light, split: picture.split ?? null }));
      await tab.open(frame, { width: FRAME.width, height: FRAME.height });
      writeFileSync(join(out, picture.file), await tab.shoot());
      console.log(`  ${picture.file}`);
    }
  } finally {
    // Tidying up never hides what went wrong before it.
    try {
      await edge?.close();
    } catch (problem) {
      console.warn(`Edge didn't close cleanly: ${problem.message}`);
    }
    if (asked.keep) console.log(`The pages shot are in ${work}`);
    else
      try {
        rmSync(work, { recursive: true, force: true, maxRetries: 30, retryDelay: 500 }); // Edge's helpers can hold it a few seconds
      } catch (problem) {
        console.warn(`Couldn't remove ${work}: ${problem.message}`);
      }
  }
}

/** Run as `node scripts/readme-pictures.mjs`, not imported by its tests: the same file, through a
 * link or a short name too. */
function runDirectly() {
  try {
    const real = (path) => realpathSync(path).toLowerCase();
    return real(resolve(process.argv[1] ?? "")) === real(fileURLToPath(import.meta.url));
  } catch {
    return false;
  }
}

if (runDirectly()) {
  main().catch((problem) => {
    console.error(problem.message);
    process.exitCode = 1;
  });
}
