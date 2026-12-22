// Run with: node --test "scripts/*.test.mjs"
import assert from "node:assert/strict";
import { existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { basename, join } from "node:path";
import { describe, it } from "node:test";
import { fileURLToPath } from "node:url";
import {
  boxesToRetake,
  drawSettled,
  EDGE_SWITCHES,
  EDGES,
  FONTS,
  FRAME,
  framePage,
  GRID,
  inWords,
  lookName,
  PICTURES,
  pageName,
  parseArgs,
  README_THEME,
  SCHEMES,
  SCREEN,
  screenPage,
  splitClip,
  strayFonts,
  THEMES,
  themesPage,
  withFonts,
} from "./readme-pictures.mjs";

const root = fileURLToPath(new URL("..", import.meta.url));

describe("pictures of Tatami's screens", () => {
  it("finds the built CSS's fonts beside it, not at the drive's root", () => {
    const css = `@font-face{src:url(/assets/hanken-grotesk-latin-wght-normal-Bq3sQe9x.woff2) format("woff2")}
@font-face{src:url("/assets/fragment-mono-latin-400-normal-C1pXm8Tz.woff2")}.a{background:url(/elsewhere/x.png)}`;
    const fixed = withFonts(css);
    assert.match(fixed, /url\(hanken-grotesk-latin-wght-normal-Bq3sQe9x\.woff2\)/);
    assert.match(fixed, /url\("fragment-mono-latin-400-normal-C1pXm8Tz\.woff2"\)/);
    assert.doesNotMatch(fixed, /\/assets\//);
    assert.match(fixed, /url\(\/elsewhere\/x\.png\)/); // only the build's own assets move
  });

  it("has six looks, the three themes, Sumi first, each dark and light, each with its fonts", () => {
    assert.deepEqual(THEMES, ["sumi", "igusa", "heri"]);
    assert.deepEqual(SCHEMES, ["dark", "light"]);
    assert.deepEqual(Object.keys(FONTS), THEMES);
    assert.deepEqual(
      THEMES.map((theme) => FONTS[theme].words),
      ["Hanken Grotesk Variable", "DM Sans Variable", "Red Hat Text Variable"],
    );
    assert.equal(FONTS.heri.headings, "Red Hat Display Variable");
    assert.equal(pageName("jobs-empty", "igusa", "dark"), "jobs-empty-igusa-dark");
  });

  it("wraps a screen in the built CSS, in the theme and scheme asked for", () => {
    const body = '<main class="flex">Shrink</main>';
    const heri = screenPage(body, "index-abc.css", "heri", "light");
    assert.match(heri, /<html lang="en" data-theme="heri" style="color-scheme: light">/);
    assert.match(heri, /<link rel="stylesheet" href="assets\/index-abc\.css">/);
    assert.match(heri, /<body><main class="flex">Shrink<\/main><\/body>/);
    assert.match(screenPage(body, "index-abc.css", "sumi", "dark"), /<html lang="en" data-theme="sumi" style="color-scheme: dark">/);
  });

  it("lists words as a sentence does", () => {
    assert.equal(inWords([]), "");
    assert.equal(inWords(["sumi"]), "sumi");
    assert.equal(inWords(["sumi", "heri"]), "sumi and heri");
    assert.equal(inWords(THEMES, "or"), "sumi, igusa or heri");
  });

  it("frames the window as the README's are: 1216 across, rounded, Sumi's edge, a soft shadow", () => {
    assert.deepEqual(SCREEN, { width: 1440, height: 960 });
    assert.equal(README_THEME, "sumi");
    const { window: box } = FRAME;
    assert.equal(box.left * 2 + box.width, FRAME.width);
    assert.equal(box.height, Math.round((SCREEN.height * box.width) / SCREEN.width));
    assert.equal(box.top + box.height + 48, FRAME.height); // room below for the shadow
    const page = framePage({ dark: "shrink-sumi-dark.png", light: null, split: null });
    assert.match(page, /width: 1216px; height: 811px;/);
    assert.match(page, /border-radius: 14px;/);
    assert.match(page, /box-shadow: 0 10px 32px/);
    assert.match(page, /<img src="shrink-sumi-dark.png"/);
    assert.equal(page.match(/<img /g)?.length, 1);
    assert.match(page, /inset 0 0 0 1px #36322d/); // Sumi's dark field edge only
    assert.deepEqual(Object.keys(EDGES), THEMES);
    for (const theme of THEMES) assert.deepEqual(Object.keys(EDGES[theme]), ["dark", "light"]);
    assert.deepEqual(EDGES.sumi, { dark: "#36322d", light: "#cbc9c1" });
  });

  it("cuts a screen diagonally, the light half right of the line, each half with its own edge", () => {
    assert.equal(splitClip([720, 360]), "polygon(50% 0, 100% 0, 100% 100%, 25% 100%)");
    const page = framePage({ dark: "d.png", light: "l.png", split: [720, 360] });
    const light = page.slice(page.indexOf("polygon"));
    assert.match(light, /^polygon\(50% 0, 100% 0, 100% 100%, 25% 100%\)"><img src="l.png"/);
    assert.match(light, /#cbc9c1/); // Sumi's light field edge
    assert.ok(page.indexOf('src="d.png"') < page.indexOf('src="l.png"'), "light over dark");
  });

  it("names every picture the README shows, in its order, each a screen the README's test draws", () => {
    const readme = readFileSync(join(root, "README.md"), "utf8");
    const shown = [...readme.matchAll(/\]\(docs\/readme\/([\w-]+\.png)\)/g)].map((found) => found[1]);
    assert.deepEqual(
      PICTURES.map((each) => each.file),
      shown,
    );
    assert.deepEqual(shown, ["shrink.png", "jobs.png", "card.png", "themes.png", "settings.png"]);
    const test = readFileSync(join(root, "app", "src", "test", "readme-screens.test.tsx"), "utf8");
    for (const { screen } of PICTURES) assert.match(test, new RegExp(`\\bit\\("${screen}"`), screen);
    assert.deepEqual(
      PICTURES.filter((each) => each.themes).map((each) => each.screen),
      ["shrink"],
    );
  });

  it("reads which of the README's pictures to take, always in Sumi", () => {
    assert.deepEqual(parseArgs([]), { names: [], screens: null, out: null, themes: THEMES, schemes: SCHEMES, build: true, keep: false });
    assert.deepEqual(parseArgs(["shrink", "jobs.png", "--no-build"]).names, ["shrink", "jobs"]);
    assert.equal(parseArgs(["--no-build"]).build, false);
    assert.equal(parseArgs(["--out", "C:\\pictures"]).out, "C:\\pictures"); // the README's, elsewhere
    assert.throws(() => parseArgs(["shrinking"]), /no picture called shrinking: shrink\.png, jobs\.png, card\.png, themes\.png, settings\.png\./);
    assert.throws(() => parseArgs(["--theme", "heri"]), /the README's pictures wear Sumi/);
    assert.throws(() => parseArgs(["--scheme", "light"]), /the README's pictures wear Sumi/);
  });

  it("lays the themes picture out three across, dark above and light below, each look named", () => {
    const { window: box, side, top, gap, label } = GRID;
    assert.equal(side * 2 + box.width * 3 + gap * 2, GRID.width);
    assert.equal(box.height, Math.round((SCREEN.height * box.width) / SCREEN.width));
    assert.ok(top + (box.height + label) * 2 <= GRID.height);
    assert.deepEqual(
      SCHEMES.flatMap((scheme) => THEMES.map((theme) => lookName(theme, scheme))),
      ["Sumi, the default", "Igusa", "Heri", "Sumi, light", "Igusa, light", "Heri, light"],
    );
    const shots = Object.fromEntries(THEMES.flatMap((theme) => SCHEMES.map((scheme) => [`${theme}-${scheme}`, `${theme}-${scheme}.png`])));
    const page = themesPage(shots, "index-abc.css");
    assert.match(page, /<link rel="stylesheet" href="assets\/index-abc\.css">/);
    assert.match(page, /html, body \{ margin: 0; background: transparent; \}/);
    assert.deepEqual(
      [...page.matchAll(/<img src="([\w-]+)\.png"/g)].map((found) => found[1]),
      ["sumi-dark", "igusa-dark", "heri-dark", "sumi-light", "igusa-light", "heri-light"],
    );
    assert.match(page, /left: 12px; top: 8px"><div class="window"><img src="sumi-dark\.png"/);
    assert.match(page, /left: 1076px; top: 401px"><div class="window"><img src="heri-light\.png"/);
    // Each window has its own theme's edge, in its scheme.
    assert.match(page, /igusa-dark\.png" alt=""><div class="edge" style="box-shadow: inset 0 0 0 1px #2e3931">/);
    assert.match(page, /heri-light\.png" alt=""><div class="edge" style="box-shadow: inset 0 0 0 1px #c9c5d8">/);
    assert.match(page, /<figcaption>Sumi, the default<\/figcaption>/);
  });

  it("reads which test's screens to shoot, and in which looks", () => {
    assert.deepEqual(parseArgs(["--screens", "src/x-screens.test.tsx", "--out", "C:\\shots", "--keep"]), {
      names: [],
      screens: "src/x-screens.test.tsx",
      out: "C:\\shots",
      themes: THEMES,
      schemes: SCHEMES,
      build: true,
      keep: true,
    });
    const some = parseArgs(["--screens", "x", "--out", "C:\\shots", "--theme", "heri", "--theme", "sumi", "--scheme", "light", "--theme", "heri"]);
    assert.deepEqual(some.themes, ["sumi", "heri"]); // in the themes' own order, once each
    assert.deepEqual(some.schemes, ["light"]);
    assert.throws(() => parseArgs(["--screens", "x", "--out", "C:\\shots", "--theme", "washi"]), /^Error: There's no theme called washi: --theme is sumi, igusa or heri\.$/);
    assert.throws(() => parseArgs(["--screens", "x", "--out", "C:\\shots", "--scheme", "dim"]), /^Error: There's no scheme called dim: --scheme is dark or light\.$/);
    assert.throws(() => parseArgs(["shrink", "--screens", "x"]), /not both/);
    assert.throws(() => parseArgs(["--fast"]), /doesn't know --fast/);
  });

  it("never takes a flag without its value, nor a test's screens without --out", () => {
    assert.throws(() => parseArgs(["--screens", "src/x-screens.test.tsx"]), /--screens needs --out/);
    assert.throws(() => parseArgs(["--screens"]), /--screens needs a value/);
    assert.throws(() => parseArgs(["--out"]), /--out needs a value/);
    assert.throws(() => parseArgs(["--screens", "--out", "C:\\shots"]), /--screens needs a value/);
    assert.throws(() => parseArgs(["--out", "--keep"]), /--out needs a value/);
    assert.throws(() => parseArgs(["--theme", "--keep"]), /--theme needs a value/);
    assert.throws(() => parseArgs(["--scheme"]), /--scheme needs a value/);
  });

  it("never shoots a test's screens into docs/readme/", () => {
    const readme = join(root, "docs", "readme");
    const into = (out) => () => parseArgs(["--screens", "x", "--out", out]);
    assert.throws(into(readme), /never go into docs\/readme\//);
    assert.throws(into(`${readme}\\`), /never go into docs\/readme\//);
    assert.throws(into(join(readme, "shots")), /never go into docs\/readme\//);
    assert.throws(into(join(root, "docs", "design", "..", "readme")), /never go into docs\/readme\//);
    if (process.platform === "win32") assert.throws(into(readme.toUpperCase()), /never go into docs\/readme\//); // Windows' names ignore case
    for (const beside of [join(root, "docs"), join(root, "docs", "readme-shots"), join(readme, "..", "design")])
      assert.equal(parseArgs(["--screens", "x", "--out", beside]).out, beside);
  });

  it("says which of Windows' fonts drew words in the theme's place, with what they drew", () => {
    assert.equal(strayFonts("jobs-sumi-dark", "sumi", []), null);
    assert.equal(
      strayFonts("jobs-sumi-dark", "sumi", [{ font: "Consolas", words: "2.7 GB → 1.1 GB" }]),
      'jobs-sumi-dark has words in Consolas ("2.7 GB → 1.1 GB"), not Sumi\'s own fonts: a character Hanken Grotesk Variable or Fragment Mono hasn\'t got, as Tatami bundles them?',
    );
    assert.match(
      strayFonts("jobs-heri-light", "heri", [{ font: "Segoe UI Symbol", words: "★" }, { font: "Consolas", words: "04:10" }]) ?? "",
      /^jobs-heri-light has words in Segoe UI Symbol \("★"\), Consolas \("04:10"\), not Heri's own fonts: a character Red Hat Text Variable, Red Hat Display Variable or Red Hat Mono Variable hasn't got/,
    );
  });

  it("takes a screen again only when a stage it told a size is laid out otherwise", () => {
    const right = [
      { at: 0, told: "916x590", width: 916, height: 590 },
      { at: 1, told: "16x16", width: 16, height: 17 }, // a pixel's rounding is right enough
    ];
    assert.equal(boxesToRetake(right), null);
    assert.equal(boxesToRetake([]), null); // nothing watched, nothing to take again
    const wrong = [
      { at: 1, told: "16x16", width: 16, height: 16 },
      { at: 0, told: "900x600", width: 916, height: 590 },
    ];
    assert.deepEqual(boxesToRetake(wrong), [
      { width: 916, height: 590 },
      { width: 16, height: 16 },
    ]);
    // One watched and gone before the screen was written isn't there to measure: it stays a guess.
    const gone = [{ at: 2, told: "900x600", width: 916, height: 654 }];
    assert.deepEqual(boxesToRetake(gone), [null, null, { width: 916, height: 654 }]);
  });

  it("draws the screens again only for a theme that lays a stage out otherwise", async (t) => {
    const said = t.mock.method(console, "log", () => {});
    const work = mkdtempSync(join(tmpdir(), "tatami-pictures-test-"));
    try {
      const site = join(work, "site");
      mkdirSync(site);
      // A stage's space where Edge lays it out, in each theme: Heri's band takes 10 px off it.
      const laidOut = { sumi: { width: 916, height: 590 }, igusa: { width: 916, height: 590 }, heri: { width: 916, height: 580 } };
      // The test's stand-in: one screen with one stage, told the size kept for it, or a guess.
      const drawn = [];
      const draw = (tests, into) => {
        drawn.push(into);
        const kept = join(into, "boxes.json");
        const told = existsSync(kept) ? JSON.parse(readFileSync(kept, "utf8"))["jobs-empty"][0] : { width: 900, height: 600 };
        writeFileSync(join(into, "jobs-empty.html"), `<main data-shot-box="0" data-shot-size="${told.width}x${told.height}">No jobs yet</main>`);
        return ["jobs-empty"];
      };
      // Edge's stand-in: what a page's stage is told, and where its theme lays it out.
      let page = "";
      const opened = [];
      const tab = {
        async open(path, look) {
          opened.push({ path, look });
          page = readFileSync(path, "utf8");
          return [];
        },
        async measure() {
          const theme = page.match(/data-theme="(\w+)"/)?.[1] ?? "";
          const told = page.match(/data-shot-size="(\w+)"/)?.[1] ?? "";
          return [{ at: 0, told, ...laidOut[theme] }];
        },
      };
      const settle = (theme, from) =>
        drawSettled({ tests: "src/test/pages-screens.test.tsx", screens: join(work, "screens", theme), site, css: "index-abc.css", tab, theme, from, draw });

      // Sumi, the first: drawn with a guess, measured, drawn again with what Edge measured.
      assert.deepEqual(await settle("sumi", null), ["jobs-empty"]);
      assert.equal(drawn.length, 2);
      for (const scheme of SCHEMES) {
        const shown = readFileSync(join(site, `jobs-empty-sumi-${scheme}.html`), "utf8");
        assert.match(shown, new RegExp(`<html lang="en" data-theme="sumi" style="color-scheme: ${scheme}">`));
        assert.match(shown, /data-shot-size="916x590"/);
      }
      assert.deepEqual(opened.at(-1)?.look, { ...SCREEN, scheme: "dark" }); // measured at the window's size
      // Igusa lays it out as Sumi does: Sumi's screens are taken as they are, nothing drawn.
      assert.deepEqual(await settle("igusa", join(work, "screens", "sumi")), ["jobs-empty"]);
      assert.equal(drawn.length, 2);
      assert.match(readFileSync(join(site, "jobs-empty-igusa-light.html"), "utf8"), /data-theme="igusa"[^]*data-shot-size="916x590"/);
      // Heri doesn't: its screens are drawn again, in its own folder, with its own space.
      assert.deepEqual(await settle("heri", join(work, "screens", "igusa")), ["jobs-empty"]);
      assert.deepEqual(drawn.slice(2), [join(work, "screens", "heri")]);
      assert.match(readFileSync(join(site, "jobs-empty-heri-dark.html"), "utf8"), /data-theme="heri"[^]*data-shot-size="916x580"/);
      assert.match(readFileSync(join(site, "jobs-empty-sumi-dark.html"), "utf8"), /data-shot-size="916x590"/); // Sumi's kept its own
      // Only the schemes asked for are written, and measured in the first of them.
      const lightOnly = join(work, "site-light");
      mkdirSync(lightOnly);
      opened.length = 0;
      await drawSettled({ tests: "x", screens: join(work, "light", "heri"), site: lightOnly, css: "index-abc.css", tab, theme: "heri", schemes: ["light"], from: join(work, "screens", "heri"), draw });
      assert.deepEqual(readdirSync(lightOnly), ["jobs-empty-heri-light.html"]);
      assert.deepEqual(
        opened.map(({ path, look }) => [basename(path), look.scheme]),
        [["jobs-empty-heri-light.html", "light"]],
      );
      assert.equal(drawn.length, 3);
      assert.deepEqual(
        said.mock.calls.map((call) => call.arguments[0]),
        ["Sumi", "Heri"].map((theme) => `Drawing the screens again for ${theme}, with their stages' space as Edge lays them out…`),
      );
    } finally {
      rmSync(work, { recursive: true, force: true });
    }
  });

  it("starts Edge headless, on the processor, words in greys, signed out, without sync or extensions", () => {
    for (const flag of [
      "--headless=new",
      "--disable-gpu",
      "--disable-lcd-text",
      "--disable-features=msImplicitSignin",
      "--disable-sync",
      "--disable-extensions",
    ])
      assert.ok(EDGE_SWITCHES.includes(flag), flag);
  });
});
