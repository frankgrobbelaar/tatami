import { ToggleGroup } from "radix-ui";
import { useId } from "react";
import { THEMES, type Theme } from "@/lib/theme";

/** What a theme's swatch draws that isn't one of its tokens: its little panel's corners, and its
 * mark, Sumi's square seal or the others' pill (the canvas's Settings board). */
const SWATCH: Record<Theme, { corner: string; mark: string; markCorner: string }> = {
  sumi: { corner: "5px", mark: "14px", markCorner: "2px" },
  igusa: { corner: "6px", mark: "30px", markCorner: "999px" },
  heri: { corner: "3px", mark: "30px", markCorner: "999px" },
};

/**
 * Tatami's three themes, each a card with its swatch: its ground, a panel (Heri's with its band)
 * and its mark (Sumi's seal, Igusa's woven rush, Heri's wisteria), in its own colours, light or
 * dark as the page is, and its name in its own heading face. It's the one place that shows a theme
 * other than the one worn, so each swatch and name wears its own (`data-theme`) and reads its
 * theme's values (--theme-*). Built on Radix's ToggleGroup, so the arrow keys move between them,
 * as they do in the Light or dark choice under it.
 */
export function ThemePicker(props: { value: Theme; onChange: (theme: Theme) => void }) {
  const id = useId();
  return (
    <div className="flex flex-col gap-2.5">
      <span id={`${id}-label`} className="font-semibold">
        Theme
      </span>
      <ToggleGroup.Root
        type="single"
        aria-labelledby={`${id}-label`}
        aria-describedby={`${id}-note`}
        value={props.value}
        onValueChange={(next) => {
          if (next) props.onChange(next as Theme); // choosing the chosen one again keeps it
        }}
        className="grid grid-cols-3 gap-3"
      >
        {THEMES.map((each) => {
          const swatch = SWATCH[each.value];
          const chosen = each.value === props.value;
          return (
            <ToggleGroup.Item
              key={each.value}
              value={each.value}
              className="press flex min-w-0 cursor-pointer flex-col gap-2.5 rounded-card border border-panel-edge p-2 pb-2.5 text-left data-[state=on]:border-[1.5px] data-[state=on]:border-accent data-[state=on]:bg-raised"
            >
              <span
                data-theme={each.value}
                aria-hidden="true"
                className="relative block h-18 overflow-hidden"
                style={{
                  borderRadius: "var(--theme-radius-field)",
                  background: "var(--theme-ground)",
                  boxShadow: "inset 0 0 0 1px var(--theme-chrome-edge)",
                }}
              >
                <span
                  className="absolute top-3 bottom-3 left-3 w-[56%] border"
                  style={{
                    borderRadius: swatch.corner,
                    background: "var(--theme-panel)",
                    borderColor: "var(--theme-panel-edge)",
                    boxShadow: "var(--theme-panel-shadow)",
                  }}
                />
                <span
                  className="bar-fill absolute top-[29px] right-3.5 h-3.5"
                  style={{ width: swatch.mark, borderRadius: swatch.markCorner }}
                />
              </span>
              <span className="flex min-h-5 items-center gap-2 px-0.5">
                <span
                  data-theme={each.value}
                  className="font-bold text-15"
                  style={{ fontFamily: "var(--theme-display)" }}
                >
                  {each.label}
                </span>
                {each.value === "sumi" && (
                  <span className="rounded-full border border-field-edge px-2 py-px font-semibold text-11.5 text-muted">
                    Default
                  </span>
                )}
                {chosen && (
                  <span
                    aria-hidden="true"
                    className="ml-auto grid size-5 shrink-0 place-items-center rounded-full bg-accent text-on-accent"
                  >
                    <svg
                      aria-hidden="true"
                      width="12"
                      height="12"
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="3.2"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                    >
                      <path d="M5 12.5l4.2 4.2L19 7" />
                    </svg>
                  </span>
                )}
              </span>
            </ToggleGroup.Item>
          );
        })}
      </ToggleGroup.Root>
      <span id={`${id}-note`} className="text-12.5 text-muted">
        A theme changes the whole look: colours, type and shapes.
      </span>
    </div>
  );
}
