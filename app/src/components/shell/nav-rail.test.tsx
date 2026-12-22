import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { EngineProvider } from "@/lib/engine";
import { fakeEngine, READY } from "@/test/engine";
import { JOBS, NOTHING_RUNNING, NOW, PAUSED, WAITING } from "@/test/shrinking";
import { NavRail } from "./nav-rail";

const shell = vi.hoisted(() => ({ invoke: vi.fn() }));

vi.mock("@tauri-apps/api/core", () => ({ invoke: shell.invoke }));
vi.mock("@tauri-apps/api/event", () => ({ listen: async () => () => {} }));

function renderRail(page = "/") {
  const queries = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={queries}>
      <EngineProvider>
        <MemoryRouter initialEntries={[page]}>
          <NavRail />
        </MemoryRouter>
      </EngineProvider>
    </QueryClientProvider>,
  );
}

/** The tiles lit while `page` is open. */
function litOn(page: string): string[] {
  renderRail(page);
  return screen
    .getAllByRole("link")
    .filter((tile) => tile.getAttribute("aria-current") === "page")
    .map((tile) => tile.textContent ?? "");
}

describe("NavRail", () => {
  beforeEach(() => {
    shell.invoke.mockImplementation(async (command: string) =>
      command === "engine_status" ? READY : undefined,
    );
    fakeEngine({ "/jobs": NOTHING_RUNNING });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    shell.invoke.mockReset();
  });

  it("lists Tatami's places in order", () => {
    renderRail();

    expect(screen.getAllByRole("link").map((tile) => tile.textContent)).toEqual([
      "Shrink",
      "Jobs",
      "Settings",
    ]);
  });

  it.each([
    ["/", "Shrink"],
    ["/jobs", "Jobs"],
    ["/settings", "Settings"],
    ["/settings/about", "Settings"],
  ])("keeps the place of %s lit: %s", (page, tile) => {
    expect(litOn(page)).toEqual([tile]);
  });

  it("carries the running job's progress on Jobs, by work and never ahead", async () => {
    fakeEngine({ "/jobs": { ...JOBS, now: { ...NOW, progress: 0.3649 } } });
    renderRail();

    expect(await screen.findByRole("link", { name: "Jobs, 36% done" })).toBeInTheDocument();
    expect(screen.getByText("36%")).toHaveAttribute("aria-hidden", "true");
  });

  it("says a paused job is paused", async () => {
    fakeEngine({ "/jobs": { ...JOBS, now: PAUSED } });
    renderRail();

    expect(await screen.findByRole("link", { name: "Jobs, 36% done, paused" })).toBeInTheDocument();
  });

  it("has no badge while nothing runs, or before a job's first night", async () => {
    fakeEngine({ "/jobs": { ...JOBS, now: WAITING } });
    renderRail();

    // Asked and answered: the waiting job has no figure to show yet.
    await screen.findByRole("link", { name: "Jobs" });
    await new Promise((settle) => setTimeout(settle, 50));
    expect(screen.getByRole("link", { name: "Jobs" })).toBeInTheDocument();
    expect(screen.queryByText("0%")).not.toBeInTheDocument();
  });
});
