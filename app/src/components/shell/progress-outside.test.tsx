import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { EngineProvider, type Jobs } from "@/lib/engine";
import { fakeEngine, READY } from "@/test/engine";
import { JOBS, JOBS_NOW, NOTHING_RUNNING, NOW, PAUSED } from "@/test/shrinking";
import { ProgressOutside } from "./progress-outside";

const shell = vi.hoisted(() => ({ invoke: vi.fn(), setProgressBar: vi.fn() }));

vi.mock("@tauri-apps/api/core", () => ({ invoke: shell.invoke }));
vi.mock("@tauri-apps/api/event", () => ({ listen: async () => () => {} }));
vi.mock("@tauri-apps/api/window", () => ({
  getCurrentWindow: () => ({ setProgressBar: shell.setProgressBar }),
}));

function renderOutside(jobs: Jobs) {
  fakeEngine({ "/jobs": jobs });
  const queries = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={queries}>
      <EngineProvider>
        <ProgressOutside />
      </EngineProvider>
    </QueryClientProvider>,
  );
}

describe("ProgressOutside", () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"], now: JOBS_NOW });
    shell.invoke.mockImplementation(async (command: string) =>
      command === "engine_status" ? READY : undefined,
    );
    shell.setProgressBar.mockResolvedValue(undefined);
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
    shell.invoke.mockReset();
    shell.setProgressBar.mockReset();
  });

  it("shows the running job on the taskbar button and in the tray's tooltip", async () => {
    renderOutside(JOBS);

    await waitFor(() =>
      expect(shell.setProgressBar).toHaveBeenCalledWith({ status: "normal", progress: 36 }),
    );
    expect(shell.invoke).toHaveBeenCalledWith("set_tray_tooltip", {
      words: "36% · done Fri about 04:10",
    });
  });

  it("shows a paused job as paused", async () => {
    renderOutside({ ...JOBS, now: PAUSED });

    await waitFor(() =>
      expect(shell.setProgressBar).toHaveBeenCalledWith({ status: "paused", progress: 36 }),
    );
    expect(shell.invoke).toHaveBeenCalledWith("set_tray_tooltip", { words: "paused at 36%" });
  });

  it("shows a job waiting for the owner as held up, and says what for", async () => {
    renderOutside({ ...JOBS, now: { ...NOW, waitingFor: "room on D:" } });

    await waitFor(() =>
      expect(shell.setProgressBar).toHaveBeenCalledWith({ status: "paused", progress: 36 }),
    );
    expect(shell.invoke).toHaveBeenCalledWith("set_tray_tooltip", {
      words: "36% · waiting for room on D:",
    });
  });

  it("clears both while nothing runs", async () => {
    renderOutside(NOTHING_RUNNING);

    await waitFor(() => expect(shell.setProgressBar).toHaveBeenCalledWith({ status: "none" }));
    expect(shell.invoke).toHaveBeenCalledWith("set_tray_tooltip", { words: null });
  });
});
