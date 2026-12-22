import { describe, expect, it } from "vitest";
import tokens from "@/styles/tokens.css?raw";
import { cn, fontSizes, radii } from "./utils";

/** The names of a scale's tokens, as tokens.css writes them: 12\.5 is text-12.5. A size's line
 * height (--text-9\.5--line-height) isn't a size of its own. */
function tokenNames(prefix: string) {
  return [...tokens.matchAll(new RegExp(`--${prefix}-([\\w\\\\.-]+):`, "g"))]
    .map((match) => (match[1] ?? "").replaceAll("\\.", "."))
    .filter((name) => !name.includes("--"));
}

describe("cn", () => {
  it("keeps a font size next to a colour", () => {
    expect(cn("text-13", "text-muted")).toBe("text-13 text-muted");
    expect(cn("text-12.5", "text-accent-fg")).toBe("text-12.5 text-accent-fg");
  });

  it("lets the later of two font sizes win", () => {
    expect(cn("text-13", "text-15")).toBe("text-15");
  });

  it("lets the later of two radii win", () => {
    expect(cn("rounded-card", "rounded-panel")).toBe("rounded-panel");
    expect(cn("rounded-panel", "rounded-full")).toBe("rounded-full");
  });

  it("drops classes that are switched off", () => {
    expect(cn("press", false && "bar-fill", undefined)).toBe("press");
  });

  it("knows every font size and radius in tokens.css", () => {
    expect(fontSizes).toEqual(tokenNames("text"));
    expect(radii).toEqual(tokenNames("radius"));
  });
});
