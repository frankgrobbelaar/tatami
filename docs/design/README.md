# Tatami's screens

These are snapshots of Tatami's design canvases, saved as plain pages by
[scripts/design-snapshot.mjs](../../scripts/design-snapshot.mjs). The canvases themselves are the
source of truth. They're the owner's and private; these snapshots are the shared copy.

[Tatami Looks](https://claude.ai/artifact/7fs9VCPKfinLowoh4nPenq) shows three looks for Tatami:
Sumi, Igusa and Heri. The owner chose to have all three as themes, with Sumi as the default
(2026-12-22). Each look is drawn on these screens:
- Shrink;
- Jobs;
- a video's card (a finished video, before and after);
- Settings (its General section has the theme choice);
- Shrink again, in light.

The canvas has two pages. On the first, the Main board ([looks.html](looks.html)) sets the three
looks side by side with their colours and type, and the record of the choice. Under it, each look
has its own row of boards ([looks/](looks/), such as `Sumi-Shrink.html`). The second page, "Shared
screens", has each screen once (`Shrink.html`, `Jobs.html`, `FileCard.html`, `Settings.html`),
drawn in Sumi; on the canvas, Tweaks switch it to any look, in light or dark.

Jobs was drawn again on 2026-12-25, before it was built (the owner: "Update the design first for
me", then "Looks great, build it"): Next across the page, each job waiting with its handle, place,
Run now and menu, and Done under it below a rule, left-aligned. The board is taller (1280 × 1080)
and can be played on the canvas: drag a job, move it from its menu, Run now and Swap back.

Every name on the boards is made up. The only real name is the graphics card in Settings › This PC.

To refresh a canvas's pages, read the canvas with Claude's Artifact tool (it saves it as a folder
holding `project/canvas.json`), then run `node scripts/design-snapshot.mjs --<canvas> <folder>`.
Never edit the pages by hand.

## Drawn after building

[languages.html](languages.html) is Only these languages (2026-12-23), drawn after it was built
rather than on a canvas, the owner having asked for it built at once: Shrink's Sound and subtitles
menu, Settings › Shrinking's row for Whisper, and a finished video's card saying what was left out,
in Sumi dark and light, its pictures in [languages/](languages/). They're Tatami's own screens
with made-up data, drawn by `app/src/features/shrink/languages-screens.test.tsx`. To take them
again: `node scripts/readme-pictures.mjs --screens app/src/features/shrink/languages-screens.test.tsx
--out <folder> --theme sumi`, then copy `languages-<screen>-sumi-<scheme>.png` here as
`<screen>-<scheme>.png`.

[controls.html](controls.html) is the job now's controls (2026-12-31), drawn after they were
built for the same reason: the job's menu with End after this video, the job ending after the
video it's on with Keep going, Done with a job that ended early, and a job waiting for its night
with Start now, in Sumi dark and light, its pictures in [controls/](controls/). They're drawn by
`app/src/features/jobs/controls-screens.test.tsx` and taken again the same way, from
`controls-<screen>-sumi-<scheme>.png`.

[shrink-says.html](shrink-says.html) is what Shrink says before a job starts (2026-12-31), drawn
after it was built too: the videos a copy couldn't keep whole, each with why under its name, and a
drive that isn't connected, in Sumi dark and light, its pictures in [shrink-says/](shrink-says/).
They're drawn by `app/src/test/pages-screens.test.tsx` and taken again the same way, from
`shrink-<screen>-sumi-<scheme>.png`.
