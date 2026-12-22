# Tailwind, shadcn/ui, icons and fonts (styling)

[Tailwind CSS 4](https://tailwindcss.com) styles the UI from the design tokens: Kura's Cinema
tokens, standing in until Tatami's three themes are built ([design.md](../design.md)). New
components start from [shadcn/ui](https://ui.shadcn.com) (copied into the repo, built on
[Radix](https://www.radix-ui.com) primitives) and are restyled to the tokens. Icons are
[Lucide](https://lucide.dev); fonts come from [Fontsource](https://fontsource.org) so they work
offline.

## The tokens

`app/src/styles/tokens.css` is Cinema for now, value for value from Kura's canvas; Sumi, Igusa and
Heri replace it from the Tatami Looks canvas. It is a Tailwind `@theme` block, so each token
becomes classes:

- `--color-accent` → `bg-accent`, `text-accent`, `border-accent`, `fill-accent`, with opacity
  modifiers like `bg-accent/12`.
- `--text-13` → `text-13`; `--radius-22` → `rounded-22`.
- `--breakpoint-standard` (900 px) and `--breakpoint-wide` (1440 px) → `standard:` and `wide:`.
- `--ease-cinema`, `--animate-fade-up`… → `ease-cinema`, `animate-fade-up`.

Tailwind's own colours, sizes, radii, shadows and breakpoints are switched off (`--color-*:
initial`…), so `bg-blue-500` or `text-sm` simply don't exist. Spacing keeps Tailwind's 4 px steps
(`p-5` is 20 px, `gap-4.5` is 18 px).

`app/src/styles/global.css` imports Tailwind and the tokens, then adds:

- base styles: light or dark as the window is (`color-scheme: light dark`), body font and size,
  the accent focus ring, thin scrollbars, and no motion when Windows' animation effects are off;
- `press` (hover and press feedback) and `lift` (cards rising on hover);
- `page-top`, a page's top that stays put while the page scrolls under it, with the band below
  it (see [app/AGENTS.md](../../app/AGENTS.md));
- `status-ready`, `status-joined`, `status-converting`, `status-convert`, `status-broken`,
  `status-missing`;
- type roles: `type-display`, `type-hero`, `type-title`, `type-heading`, `type-eyebrow`.

Motion uses the tokens' times and curve (`duration-120`, `ease-cinema`, the `animate-`
entrances) and moves only `transform` and `opacity`: the rules and their checks are in
[design.md](../design.md#motion).

When the themes come, each theme sets the same tokens to its own values (its colours, its fonts,
its panels' corners), as Maku's colour schemes set its colours. A class built from a token then
follows the theme, so a screen uses the token for the job, never a theme's value, and is checked
in all six combinations.

When adding a token, also add size and radius names to `fontSizes` and `radii` in
`app/src/lib/utils.ts` (a test fails if they drift), so `cn()` merges them correctly.

## cn()

`cn()` (in `lib/utils.ts`) joins class names and resolves conflicts, so a component's defaults
can be overridden: `cn("text-13", className)`. It uses tailwind-merge, taught Cinema's px-named
scales; without that it would mistake `text-13` for a colour and drop it.

## shadcn/ui and Radix

`app/components.json` configures the shadcn CLI (aliases, CSS file, Lucide). To add a component:

```powershell
cd app; pnpm dlx shadcn@latest add switch
```

It lands in `src/components/ui/` as our own code. Then make it Cinema: shadcn's colour names
(`bg-primary`, `text-muted-foreground`, `border-input`…) don't exist here, so map them:

| shadcn | Cinema |
| --- | --- |
| `bg-background`, `text-foreground` | `bg-window`, `text-fg` |
| `bg-primary`, `text-primary-foreground` | `bg-accent`, `text-on-accent` |
| `bg-secondary`, `bg-muted` | `bg-field` (a field or button), `bg-well` (behind choices) |
| `text-muted-foreground` | `text-fg-muted` |
| `bg-accent` (hover rows) | `bg-tint/8` |
| `bg-card`, `bg-popover` | `bg-glass`, `bg-dialog` |
| `border`, `border-input` | `border-edge`, `border-field-edge` |
| `ring-ring` | the global amber focus ring |
| `bg-destructive` | `bg-danger text-on-danger` |
| `rounded-md`, `rounded-lg` | `rounded-14`, `rounded-18` (buttons and chips: `rounded-full`) |

Check the result against the boards and run `pnpm check`. Radix supplies keyboard handling, focus
management and ARIA, so keep its structure and change only the styling. The CLI may add CSS to
`global.css`; keep only what the component needs.

`ui/button.tsx` shows the pattern: shadcn's structure, `cva` variants, Cinema classes.
`ui/switch.tsx` (Settings' toggles) and `ui/segmented.tsx` (one choice from a few, such as Same as
Windows, Light or Dark) are small wrappers written straight on Radix's Switch and ToggleGroup, with
no shadcn code in them.

## Icons

`lucide-react`, imported one by one (`import { House } from "lucide-react"`). The boards use 1.8
to 2.4 px strokes at 14 to 22 px. Decorative icons get `aria-hidden="true"`; icon-only buttons get
an `aria-label`.

## Fonts

`@fontsource-variable/manrope` and `@fontsource-variable/geist-mono` are imported in `main.tsx`,
so Vite bundles the font files and Tatami never fetches fonts from the internet. Families in CSS:
`"Manrope Variable"` and `"Geist Mono Variable"` (the `font-sans` and `font-mono` tokens).

These are Cinema's. The themes bring their own, bundled from Fontsource the same way: Hanken
Grotesk and Fragment Mono (Sumi), DM Sans and DM Mono (Igusa), Red Hat Display, Text and Mono
(Heri). A character a font lacks comes out in another font, so whatever a screen shows must be in
all of them ([design.md](../design.md#the-three-themes)).

## Upgrading

Keep `tailwindcss` and `@tailwindcss/vite` on the same version. After an upgrade, open each screen
built so far and compare with its board.
