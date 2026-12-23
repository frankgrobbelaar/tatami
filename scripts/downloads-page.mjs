// Builds Tatami's downloads page: every published version, newest first, with its notes and its
// installer. The downloads workflow publishes it on GitHub Pages after each release.
//
//   node scripts/downloads-page.mjs <folder>                     # reads the releases from GitHub
//   node scripts/downloads-page.mjs <folder> --releases <file>   # from a saved list, to preview
//
// See docs/releasing.md.
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { compareVersions, parseVersion } from "./versioning.mjs";

const REPOSITORY = "frankgrobbelaar/tatami";

// Tatami's mark, in Sumi, its default theme (app/src-tauri/icons/tatami.svg): a four-and-a-half-mat
// room seen from above, four mats turning round the half mat at its centre, stamped like a seal.
const LOGO = `<svg viewBox="0 0 64 64" width="32" height="32" aria-hidden="true">
  <rect width="64" height="64" rx="15" fill="#1f1c1a"/>
  <rect x="1" y="1" width="62" height="62" rx="14" fill="none" stroke="#3a3530" stroke-width="2"/>
  <g fill="none" stroke="#f4f1ec" stroke-width="3.2">
    <rect x="14" y="14" width="36" height="36" rx="4"/>
    <path d="M14 26H38M38 14V38M26 38H50M26 26V50"/>
  </g>
  <rect x="26" y="26" width="12" height="12" fill="#ff6b4a"/>
</svg>`;

// The same room, drawn large and faint behind the page's top, its half mat the seal.
const PLAN = `<svg class="plan" viewBox="0 0 24 24" aria-hidden="true">
  <g fill="none" stroke="currentColor" stroke-width="0.45">
    <rect x="2" y="2" width="20" height="20" rx="1.4"/>
    <path d="M2 8.67H15.33M15.33 2V15.33M8.67 15.33H22M8.67 8.67V22"/>
  </g>
  <rect class="seal" x="8.67" y="8.67" width="6.66" height="6.66"/>
</svg>`;

export function escapeHtml(text) {
  return String(text)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function inline(text) {
  return escapeHtml(text)
    .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2">$1</a>')
    .replace(/(^|[\s(])(https?:\/\/[^\s<)]+)/g, '$1<a href="$2">$2</a>')
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/`([^`]+)`/g, "<code>$1</code>");
}

/** The little Markdown the changelog uses: headings, lists (with wrapped lines), links, bold, code. */
export function markdown(text) {
  const html = [];
  let list = null;
  let paragraph = [];
  const close = () => {
    if (paragraph.length) html.push(`<p>${inline(paragraph.join(" "))}</p>`);
    if (list) html.push(`<ul>${list.map((item) => `<li>${inline(item)}</li>`).join("")}</ul>`);
    paragraph = [];
    list = null;
  };
  for (const raw of String(text).replaceAll("\r\n", "\n").split("\n")) {
    const line = raw.trim();
    const heading = /^#{1,6} (.+)$/.exec(line);
    const item = /^[-*] (.+)$/.exec(line);
    if (!line) {
      close();
    } else if (heading) {
      close();
      html.push(`<h3>${inline(heading[1])}</h3>`);
    } else if (item) {
      if (paragraph.length) close();
      list ??= [];
      list.push(item[1]);
    } else if (list && /^\s/.test(raw)) {
      list[list.length - 1] += ` ${line}`;
    } else {
      if (list) close();
      paragraph.push(line);
    }
  }
  close();
  return html.join("\n");
}

/** Splits release notes into what's new and the list of every commit after it. */
function splitNotes(body) {
  const text = String(body ?? "").replaceAll("\r\n", "\n");
  const at = text.search(/^### Every change/m);
  return at === -1 ? [text, ""] : [text.slice(0, at), text.slice(at)];
}

function day(iso) {
  const options = { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" };
  return new Date(iso).toLocaleDateString("en-GB", options);
}

function megabytes(bytes) {
  return `${(bytes / 1e6).toFixed(1)} MB`;
}

/** Published versions, newest first, each with its installer and notices. */
export function versions(releases) {
  return releases
    .filter((release) => !release.draft && !release.prerelease)
    .map((release) => ({ release, version: String(release.tag_name).replace(/^v/, "") }))
    .filter(({ version }) => parseVersion(version))
    .sort((a, b) => compareVersions(b.version, a.version))
    .map(({ release, version }) => ({
      version,
      date: day(release.published_at),
      notes: release.body ?? "",
      page: release.html_url,
      installer: release.assets?.find((asset) => /_x64-setup\.exe$/.test(asset.name)) ?? null,
      notices: release.assets?.find((asset) => asset.name === "THIRD-PARTY-NOTICES.txt") ?? null,
    }));
}

// What a PC needs for Tatami (the README says the same). Tatami tests each PC when it's set up and
// uses what works there; its times are measured there, never assumed.
const NEEDS = [
  ["Tatami", "Windows 10 or 11, 64-bit, and 8 GB of memory", "16 GB of memory"],
  [
    "Shrinking",
    "Any PC: without a graphics card that can, the processor does it, more slowly",
    "A graphics card that makes HEVC 10-bit: NVIDIA GTX 10 series or newer, AMD Radeon RX 5000 or newer, or Intel graphics from 7th-generation Core on, Arc included",
  ],
  [
    "Smallest (AV1)",
    "The processor, which takes hours a film",
    "A card that makes AV1: NVIDIA RTX 40 or 50, AMD Radeon RX 7000 or newer, or Intel Arc and Core Ultra graphics",
  ],
  ["Space", "About 260 MB for Tatami and ffmpeg", "Room on each drive for the smaller copies while they're made"],
];

function needs() {
  const rows = NEEDS.map(
    ([part, works, best]) =>
      `<tr><th scope="row">${escapeHtml(part)}</th><td>${escapeHtml(works)}</td><td>${escapeHtml(best)}</td></tr>`,
  ).join("\n");
  return `<section class="panel" aria-labelledby="needs">
  <h2 id="needs">What your PC needs</h2>
  <p>Tatami runs on any 64-bit Windows 10 or 11 PC, with a graphics card or without. It tests your PC when it's set up, uses what works there, and times it there. A graphics card makes shrinking much quicker; every copy is checked the same way, so the result looks the same either way. On the PC it was built on, with a GTX 1660 Super and a six-core processor, a 22-minute 480p episode took about a minute and a half: measured, shrunk and checked.</p>
  <div class="table"><table>
<thead><tr><th scope="col">For</th><th scope="col">It works with</th><th scope="col">Best with</th></tr></thead>
<tbody>
${rows}
</tbody>
</table></div>
  <p class="note">Nothing needs installing by hand: the installer lists everything Tatami downloads.</p>
</section>`;
}

function downloadButton(version) {
  if (!version.installer) return "";
  return `<a class="button primary" href="${escapeHtml(version.installer.browser_download_url)}">Download for Windows</a>`;
}

function fileLine(version) {
  if (!version.installer) return "";
  const { name, size, digest } = version.installer;
  const hash = digest?.startsWith("sha256:")
    ? `<span class="hash">SHA-256 ${escapeHtml(digest.slice(7))}</span>`
    : "";
  return `<p class="file"><span>${escapeHtml(name)} · ${megabytes(size)}</span>${hash}</p>`;
}

function notesBlock(version) {
  const [whatsNew, everyChange] = splitNotes(version.notes);
  const every = everyChange.trim()
    ? `<details><summary>Every change in ${escapeHtml(version.version)}</summary>${markdown(everyChange)}</details>`
    : "";
  return `${markdown(whatsNew)}${every}`;
}

function hero(latest, repository) {
  if (!latest) {
    return `<section class="hero" aria-labelledby="latest">
  ${PLAN}
  <p class="eyebrow">Downloads</p>
  <h1 id="latest">Tatami is on its way</h1>
  <p class="lede">No version has been released yet. Each one will appear here, newest first, with
  what changed and a download for Windows.</p>
  <div class="actions"><a class="button primary" href="${repository}">Tatami on GitHub</a></div>
</section>`;
  }
  return `<section class="hero" aria-labelledby="latest">
  ${PLAN}
  <p class="eyebrow">Latest version</p>
  <h1 id="latest">Tatami ${escapeHtml(latest.version)}</h1>
  <p class="lede">Released ${escapeHtml(latest.date)} · Windows 10 and 11, 64-bit</p>
  <div class="actions">${downloadButton(latest)}
    <a class="button ghost" href="${escapeHtml(latest.page)}">Release on GitHub</a></div>
  ${fileLine(latest)}
</section>`;
}

function previous(older) {
  if (!older.length) return "";
  const rows = older
    .map(
      (version) => `<details class="version">
  <summary><span class="name">Tatami ${escapeHtml(version.version)}</span><span class="date">${escapeHtml(version.date)}</span></summary>
  <div class="body">
    <div class="actions">${version.installer ? `<a class="button small" href="${escapeHtml(version.installer.browser_download_url)}">Download ${escapeHtml(version.version)}</a>` : ""}
      <a class="button small ghost" href="${escapeHtml(version.page)}">Release on GitHub</a></div>
    ${fileLine(version)}
    ${notesBlock(version)}
  </div>
</details>`,
    )
    .join("\n");
  return `<section class="panel" aria-labelledby="older"><h2 id="older">Earlier versions</h2>${rows}</section>`;
}

export function renderPage(releases, repository = `https://github.com/${REPOSITORY}`) {
  const all = versions(releases);
  const [latest, ...older] = all;
  const whatsNew = latest
    ? `<section class="panel" aria-labelledby="new"><h2 id="new">What's new in ${escapeHtml(latest.version)}</h2>${notesBlock(latest)}</section>`
    : "";
  return `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Tatami downloads</title>
<meta name="description" content="Download Tatami for Windows: the latest version and every earlier one, with what changed.">
<link rel="icon" href="data:image/svg+xml,${encodeURIComponent(LOGO.replace(' width="32" height="32"', ""))}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Fragment+Mono&family=Hanken+Grotesk:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>
  /* Sumi, Tatami's default theme: warm ink and the vermilion of a name seal. */
  :root {
    color-scheme: dark;
    --window: #121110; --chrome: #0d0c0b; --glass: #1a1816; --raised: #221f1c; --edge: #2c2925;
    --field: #1f1c1a; --field-edge: #36322d;
    --fg: #f4f1ec; --fg-soft: #d4cfc7; --fg-muted: #a8a198; --fg-faint: #8b857b;
    --accent: #ff6b4a; --on-accent: #2b0a02; --accent-fg: #ff9479; --accent-fg-hover: #ffb3a1;
    --sans: "Hanken Grotesk", system-ui, sans-serif; --mono: "Fragment Mono", ui-monospace, monospace;
    --ease: cubic-bezier(.2, .8, .2, 1);
  }
  * { box-sizing: border-box; }
  body { margin: 0; background: var(--window); color: var(--fg); font: 15px/1.6 var(--sans); }
  a { color: var(--accent-fg); transition: color 120ms var(--ease); }
  a:hover { color: var(--accent-fg-hover); }
  main, header, footer { width: min(880px, 100% - 32px); margin-inline: auto; }
  header { display: flex; align-items: center; gap: 12px; padding: 28px 0 20px; }
  header .word { font-weight: 700; font-size: 20px; letter-spacing: -0.01em; }
  header nav { margin-left: auto; }
  header nav a { color: var(--fg-muted); text-decoration: none; font-weight: 600; }
  header nav a:hover { color: var(--fg); }
  main { display: grid; gap: 20px; }
  .hero { position: relative; overflow: hidden; background: var(--chrome); border: 1px solid var(--edge);
    border-radius: 14px; padding: 36px 32px; }
  .plan { position: absolute; right: -36px; top: -36px; width: 260px; height: 260px;
    color: rgb(244 241 236 / 0.09); }
  .plan .seal { fill: var(--accent); }
  .hero > *:not(.plan) { position: relative; }
  .eyebrow { display: inline-flex; align-items: center; gap: 9px; margin: 0 0 16px;
    font: 500 12px/1 var(--mono); letter-spacing: 0.08em; text-transform: uppercase; color: var(--fg-muted); }
  .eyebrow::before { content: ""; width: 8px; height: 8px; background: var(--accent); }
  h1 { margin: 0; font-size: clamp(34px, 7vw, 52px); line-height: 1.05; font-weight: 700;
    letter-spacing: -0.025em; }
  .lede { margin: 10px 0 0; color: var(--fg-soft); max-width: 34em; }
  .actions { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 22px; }
  .button { display: inline-flex; align-items: center; justify-content: center; min-height: 44px;
    padding: 0 22px; border-radius: 999px; font-weight: 700; text-decoration: none;
    border: 1px solid var(--field-edge); color: var(--fg); background: var(--field);
    transition: transform 120ms var(--ease), background-color 120ms var(--ease), color 120ms var(--ease); }
  .button:hover { color: var(--fg); background: var(--raised); }
  .button:active { transform: scale(0.97); }
  .button.primary { background: var(--accent); color: var(--on-accent); border-color: var(--accent); }
  .button.primary:hover { background: var(--accent-fg); color: var(--on-accent); }
  .button.small { min-height: 36px; padding: 0 16px; font-size: 14px; }
  .file { margin: 16px 0 0; display: grid; gap: 2px; font: 12px/1.6 var(--mono); color: var(--fg-muted); }
  .hash { overflow-wrap: anywhere; color: var(--fg-faint); }
  .panel { background: var(--glass); border: 1px solid var(--edge); border-radius: 14px; padding: 24px 28px; }
  h2 { margin: 0 0 6px; font-size: 20px; font-weight: 700; letter-spacing: -0.01em; }
  h3 { margin: 18px 0 4px; font: 500 12px/1.6 var(--mono); text-transform: uppercase;
    letter-spacing: 0.08em; color: var(--fg-muted); }
  ul { margin: 6px 0 0; padding-left: 20px; list-style: square; }
  li { margin: 4px 0; color: var(--fg-soft); }
  li::marker { color: var(--accent); }
  p { color: var(--fg-soft); }
  code { font: 13px var(--mono); background: var(--field); padding: 1px 6px; border-radius: 6px; }
  details { margin-top: 14px; }
  summary { cursor: pointer; font-weight: 600; color: var(--fg); }
  summary:focus-visible, a:focus-visible { outline: 2px solid var(--accent); outline-offset: 3px; border-radius: 9px; }
  details li { font-size: 14px; }
  details[open] > :not(summary) { animation: unfold 320ms var(--ease); }
  @keyframes unfold { from { opacity: 0; transform: translateY(-4px); } }
  .version { border-top: 1px solid var(--edge); padding-top: 14px; }
  .version summary { display: flex; align-items: baseline; gap: 10px; list-style: none; }
  .version summary::-webkit-details-marker { display: none; }
  .version summary::before { content: ""; width: 7px; height: 7px; border: solid var(--fg-muted);
    border-width: 0 2px 2px 0; transform: rotate(-45deg); transition: transform 200ms var(--ease); }
  .version[open] summary::before { transform: rotate(45deg); }
  .version .date { margin-left: auto; color: var(--fg-muted); font: 13px/1.8 var(--mono); }
  .version .body { padding: 4px 0 6px; }
  .table { overflow-x: auto; margin-top: 14px; border: 1px solid var(--edge); border-radius: 12px; }
  table { width: 100%; border-collapse: collapse; font-size: 14px; }
  thead tr { background: var(--raised); }
  th, td { padding: 12px 16px; text-align: left; vertical-align: top; }
  th { font-weight: 700; color: var(--fg); }
  td { color: var(--fg-soft); }
  tbody tr { border-top: 1px solid var(--edge); }
  .note { margin: 12px 0 0; font-size: 13px; color: var(--fg-faint); }
  .facts { display: grid; gap: 10px; margin: 8px 0 0; padding: 0; list-style: none; }
  .facts li { color: var(--fg-soft); margin: 0; }
  .facts strong { color: var(--fg); }
  footer { padding: 28px 0 48px; color: var(--fg-faint); font-size: 13px; }
  footer p { color: var(--fg-faint); margin: 4px 0; }
  @media (max-width: 560px) {
    .hero { padding: 28px 22px; }
    .plan { width: 150px; height: 150px; right: -50px; top: -50px; }
    .panel { padding: 20px; }
  }
  @media (prefers-reduced-motion: reduce) {
    *, *::before { transition: none !important; animation: none !important; }
  }
</style>
</head>
<body>
<header>${LOGO}<span class="word">Tatami</span><nav><a href="${repository}">GitHub</a></nav></header>
<main>
${hero(latest, repository)}
${whatsNew}
<section class="panel" aria-labelledby="before">
  <h2 id="before">Before you install</h2>
  <ul class="facts">
    <li><strong>Your videos stay on your PC.</strong> Tatami works on the videos already there, and everything it does happens there too: it never uploads, searches for or shares videos. Use it with videos you have the right to keep and change.</li>
    <li><strong>Windows SmartScreen warns once.</strong> Tatami isn't code-signed: choose More info, then Run anyway.</li>
    <li><strong>No admin rights needed.</strong> Tatami installs for you alone, keeps its data apart, and uninstalling it never touches your videos.</li>
    <li><strong>It updates itself.</strong> Once installed, Tatami offers each new version and shows what changed.</li>
    <li><strong>Nothing is fetched behind your back.</strong> The installer's first page lists everything Tatami downloads, such as ffmpeg, and Tatami checks each download before using it.</li>
  </ul>
</section>
${needs()}
${previous(older)}
</main>
<footer>
  <p>Tatami is free software under the <a href="${repository}/blob/main/LICENSE">MIT licence</a>.
  Each release carries the third-party notices for everything inside it.</p>
  <p>Tatami ships with no videos, and no pictures but its own.</p>
</footer>
</body>
</html>
`;
}

async function fetchReleases(repository) {
  const headers = { Accept: "application/vnd.github+json", "User-Agent": "tatami-downloads-page" };
  if (process.env.GITHUB_TOKEN) headers.Authorization = `Bearer ${process.env.GITHUB_TOKEN}`;
  const releases = [];
  for (let page = 1; ; page++) {
    const response = await fetch(`https://api.github.com/repos/${repository}/releases?per_page=100&page=${page}`, { headers });
    if (!response.ok) throw new Error(`GitHub answered ${response.status} for ${repository}'s releases.`);
    const batch = await response.json();
    releases.push(...batch);
    if (batch.length < 100) return releases;
  }
}

async function main() {
  const [folder, flag, file] = process.argv.slice(2);
  if (!folder) throw new Error("Usage: node scripts/downloads-page.mjs <folder> [--releases <file>]");
  const repository = process.env.GITHUB_REPOSITORY ?? REPOSITORY;
  const releases = flag === "--releases" ? JSON.parse(readFileSync(file, "utf8")) : await fetchReleases(repository);
  mkdirSync(folder, { recursive: true });
  writeFileSync(join(folder, "index.html"), renderPage(releases, `https://github.com/${repository}`));
  console.log(`Wrote the downloads page with ${versions(releases).length} versions.`);
}

const runDirectly = process.argv[1] && resolve(process.argv[1]).toLowerCase() === fileURLToPath(import.meta.url).toLowerCase();
if (runDirectly) {
  main().catch((error) => {
    console.error(error.message);
    process.exit(1);
  });
}
