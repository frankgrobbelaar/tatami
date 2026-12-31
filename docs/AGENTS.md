# Docs: guide for coding agents

Tatami's docs are short pages, one subject each, written for the owner and for agents. Start with
[../AGENTS.md](../AGENTS.md).

## Rules

- **Lean.** Say it once, in the right place, in plain short sentences. Use tables for lookups and
  code blocks for commands. No filler, no marketing, no history of how a page came to be.
- **Wrapped at 100 columns**, as the code is. Tables and long links may run past it.
- **The owner's words are quoted with their date**: (the owner, 2026-12-22: "…").
- **Words as the app's.** Videos, Shrink and Jobs, the themes by name; no product named where the
  app wouldn't name it ("media server apps").
- **Same commit as the code.** A change that alters how something works updates its doc too.
- **Every tool has a page** in `stack/`: what Tatami uses it for, the files, the patterns, the
  commands, gotchas and upgrading. New tool, new page (or a section in the closest page), plus a
  row with its version in the table in [README.md](README.md).
- **Decisions live in [CLAUDE.md](../CLAUDE.md)**, the owner's preferences included. Docs explain
  how things work; CLAUDE.md records what was decided.
- **Links are relative** and must resolve; anchors too.
- **`design/` is generated.** `scripts/design-snapshot.mjs` writes it from the design canvases;
  never edit those pages by hand. When one changes, refresh them (see
  [design/README.md](design/README.md)). What was drawn after building has a page of its own
  there, written by hand round pictures of Tatami's own screens; take those again when a screen
  they show changes.
- **Public pictures are made up.** The README's pictures (`readme/`) and the design boards
  (`design/`) show only frames drawn by code and made-up names: never a real film, series, photo,
  artwork or person. Any new one keeps to that.
- **`readme/` shows Tatami in Sumi**, the default theme. Its screens come from the pages in
  `design/` until Tatami's own screens replace them; from then they're taken from Tatami's own
  screens, as Kura's, Maku's and Mado's are, and taken again whenever a screen they show changes
  (the owner, 2026-10-15, for Kura: "if need be we will also need to update the README images
  with the screen changes").

## Where things go

| Subject | Page |
| --- | --- |
| How the parts fit and talk | `architecture.md` |
| Setting up, running, checking, updating dependencies | `development.md` |
| How code is written | `conventions.md` |
| How Tatami looks and behaves | `design.md` |
| The screens as drawn, in the three themes | `design/` (the Tatami Looks canvas: `design/looks.html`) |
| Versions, installer, updates, the signing key | `releasing.md` |
| One tool, in depth | `stack/<tool>.md` |
