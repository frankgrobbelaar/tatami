# Tailwind, shadcn/ui, icons and fonts (styling)

[Tailwind CSS 4](https://tailwindcss.com) styles the UI from the design tokens: Tatami's three
themes, Sumi, Igusa and Heri, each dark and light ([design.md](../design.md)). New components
start from [shadcn/ui](https://ui.shadcn.com) (copied into the repo, built on
[Radix](https://www.radix-ui.com) primitives) and are restyled to the tokens. Icons are
[Lucide](https://lucide.dev); fonts come from [Fontsource](https://fontsource.org) so they work
offline.

## The tokens

`app/src/styles/tokens.css` holds the three themes, value for value from the Tatami Looks canvas.
Its Tailwind `@theme` block names each token for its job (`--color-panel`, `--radius-card`,
`--font-display`…), and each token reads its theme's value (`--theme-panel`…), set by a block per
theme below it: `:root, [data-theme="sumi"]`, `[data-theme="igusa"]` and `[data-theme="heri"]`,
each colour a `light-dark()` pair. Each token becomes classes, and the classes follow the theme:

- `--color-accent` → `bg-accent`, `text-accent`, `border-accent`, `fill-accent`. Each theme sets
  its own washes, so use the token for the job (`bg-accent-soft`), not an opacity modifier
  (`bg-accent/12`).
- `--text-13` → `text-13`, `--text-12\.5` → `text-12.5`; `--radius-card` → `rounded-card`.
- `--breakpoint-standard` (900 px) and `--breakpoint-wide` (1440 px) → `standard:` and `wide:`.
- `--ease-tatami`, `--animate-fade-up`… → `ease-tatami`, `animate-fade-up`.

The page wears its theme as `data-theme` on `<html>` (`lib/theme.ts`, put there by the shell before
the first frame, [tauri.md](tauri.md)); with none, it's Sumi. An element can wear another theme
the same way, as the theme picker's swatches do.

Tailwind's own colours, sizes, radii, shadows and breakpoints are switched off (`--color-*:
initial`…), so `bg-blue-500` or `text-sm` simply don't exist. Spacing keeps Tailwind's 4 px steps
(`p-5` is 20 px, `gap-4.5` is 18 px).

`app/src/styles/global.css` imports Tailwind and the tokens, then adds:

- base styles: light or dark as the window is (`color-scheme: light dark`), body font and size,
  the accent focus ring, thin scrollbars, and no motion when Windows' animation effects are off;
- `press`, hover and press feedback: a wash of the element's own colour fades in on a layer under
  it, and a press squeezes it a little;
- `page-top`, a page's top that stays put while the page scrolls under it, with the band below
  it (see [app/AGENTS.md](../../app/AGENTS.md));
- the themes' textures, for the shared parts that wear them and never a screen: `bar-track` and
  `bar-fill` (a bar's track and fill, woven rush in Igusa), `rail-ground` (the rail, ribbed in
  Igusa) and `hatched` (the accent hatched, a problem's mark);
- type roles, in the theme's display face: `type-hero`, `type-title`, `type-heading`, and
  `type-eyebrow`.

Motion uses the tokens' times and curve (`duration-120`, `ease-tatami`, the `animate-`
entrances) and moves only `transform` and `opacity`: the rules and their checks are in
[design.md](../design.md#motion). A theme the owner picks fades in as one, a view transition
(`lib/theme.ts`) whose time and curve are set in `tokens.css`.

Each theme sets the same tokens to its own values: its colours, fonts, corners, depth (Heri's
bands are its panels' and the rail's shadows) and textures. A class built from a token follows
the theme, so a screen uses the token for the job, never a theme's value, never asks which theme
is on, and is checked in all six looks ([development.md](../development.md#finding-whats-cut-off)).

When adding a token, also add size and radius names to `fontSizes` and `radii` in
`app/src/lib/utils.ts` (a test fails if they drift), so `cn()` merges them correctly.

## cn()

`cn()` (in `lib/utils.ts`) joins class names and resolves conflicts, so a component's defaults
can be overridden: `cn("text-13", className)`. It uses tailwind-merge, taught Tatami's px-named
sizes and its radii; without that it would mistake `text-13` for a colour and drop it.

## shadcn/ui and Radix

`app/components.json` configures the shadcn CLI (aliases, CSS file, Lucide). To add a component:

```powershell
cd app; pnpm dlx shadcn@latest add switch
```

It lands in `src/components/ui/` as our own code. Then dress it in the tokens: shadcn's colour
names (`bg-primary`, `text-muted-foreground`, `border-input`…) don't exist here, so map them:

| shadcn | Tatami |
| --- | --- |
| `bg-background`, `text-foreground` | `bg-ground`, `text-fg` |
| `bg-primary`, `text-primary-foreground` | `bg-accent`, `text-on-accent` |
| `bg-secondary`, `bg-muted` | `bg-field` (a field or button), `bg-well` (behind choices) |
| `text-muted-foreground` | `text-muted` |
| `bg-accent` (hover rows) | `data-highlighted:bg-raised`, or `press` |
| `bg-card`, `bg-popover` | `bg-panel` with `border-panel-edge` (and `shadow-card` over the page) |
| `border`, `border-input` | `border-panel-edge`, `border-field-edge` |
| `ring-ring` | the global focus ring, in the accent's text colour |
| `bg-destructive` | none: no theme has a danger colour; a problem wears the hatched mark (`components/problem.tsx`) |
| `rounded-md`, `rounded-lg` | `rounded-field`, `rounded-card` (buttons and chips: `rounded-full`) |

Check the result against the boards and run `pnpm check`. Radix supplies keyboard handling, focus
management and ARIA, so keep its structure and change only the styling. The CLI may add CSS to
`global.css`; keep only what the component needs.

`ui/button.tsx` shows the pattern: shadcn's structure, `cva` variants, Tatami's classes.
`ui/switch.tsx` (Settings' toggles) and `ui/segmented.tsx` (one choice from a few, such as Same as
Windows, Light or Dark) are small wrappers written straight on Radix's Switch and ToggleGroup, with
no shadcn code in them.

## Icons

`lucide-react`, imported one by one (`import { House } from "lucide-react"`). The boards use 1.8
to 2.4 px strokes at 14 to 22 px. Decorative icons get `aria-hidden="true"`; icon-only buttons get
an `aria-label`.

## Fonts

Each theme's fonts are imported in `main.tsx`, so Vite bundles the font files and Tatami never
fetches fonts from the internet:

| Theme | Words (`font-sans`) | Headings (`font-display`) | Numbers and paths (`font-mono`) |
| --- | --- | --- | --- |
| Sumi | Hanken Grotesk | Hanken Grotesk | Fragment Mono |
| Igusa | DM Sans | DM Sans | DM Mono |
| Heri | Red Hat Text | Red Hat Display | Red Hat Mono |

The families with every weight in one file come as variable fonts
(`@fontsource-variable/hanken-grotesk`, `dm-sans`, `red-hat-text`, `red-hat-display`,
`red-hat-mono`; in CSS `"Hanken Grotesk Variable"`…), whose CSS lists each subset with its
`unicode-range`, so the browser loads only the latin files a screen uses. Fragment Mono and DM Mono
come in fixed weights, so only their latin files for the weights used are imported
(`@fontsource/fragment-mono/latin-400.css`, `@fontsource/dm-mono/latin-400.css` and
`latin-500.css`). All are under the SIL Open Font License 1.1, which the notices allow.

A character a font lacks comes out in another font, so whatever a screen shows must be in all of
them: Fontsource's latin subset (Basic Latin, Latin-1, the general punctuation such as `…`, `·`
and `›`). An arrow such as `→` isn't in it, so an arrow is drawn as an icon
([design.md](../design.md#the-three-themes)). The pictures check it: `readme-pictures.mjs` warns of
words that came out in one of Windows' fonts.

## Upgrading

Keep `tailwindcss` and `@tailwindcss/vite` on the same version. After an upgrade, open each screen
built so far and compare with its board.
