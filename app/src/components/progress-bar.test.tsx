import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ProgressBar } from "./progress-bar";

/** How far the bar's fill has slid in: its transform. */
function fill(bar: HTMLElement): string {
  return (bar.firstElementChild as HTMLElement).style.transform;
}

describe("ProgressBar", () => {
  it("shows each figure as it comes, and never more", () => {
    const { rerender } = render(<ProgressBar value={0} label="Downloading ffmpeg" />);
    const bar = screen.getByRole("progressbar", { name: "Downloading ffmpeg" });

    for (const figure of [3, 27, 61, 100]) {
      rerender(<ProgressBar value={figure} label="Downloading ffmpeg" />);
      expect(bar).toHaveAttribute("aria-valuenow", String(figure));
      expect(fill(bar)).toBe(`translateX(${figure - 100}%)`);
    }
  });

  it("slides its fill inside its track, gliding on the transform alone", () => {
    render(<ProgressBar value={40} label="Concert 2018.mkv" />);
    const bar = screen.getByRole("progressbar", { name: "Concert 2018.mkv" });

    // The track clips the fill, so its ends keep their shape: nothing is squashed or widened.
    expect(bar).toHaveClass("overflow-hidden");
    const inside = bar.firstElementChild as HTMLElement;
    expect(inside).toHaveClass("w-full", "transition-transform");
    expect(inside.style.width).toBe("");
  });

  it("keeps a figure out of range inside the bar", () => {
    const { rerender } = render(<ProgressBar value={-5} label="Checking" />);
    const bar = screen.getByRole("progressbar", { name: "Checking" });
    expect(bar).toHaveAttribute("aria-valuenow", "0");

    rerender(<ProgressBar value={140} label="Checking" />);
    expect(bar).toHaveAttribute("aria-valuenow", "100");
    expect(fill(bar)).toBe("translateX(0%)");
  });
});
