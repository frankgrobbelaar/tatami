import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { EngineProvider, type EngineStatus, type Pc, type Settings, type Tool } from "@/lib/engine";
import { fakeEngine, PC, PC_NO_CARD, PC_UNTESTED, READY, SETTINGS } from "@/test/engine";
import { SetupPage } from "./setup-page";

const shell = vi.hoisted(() => ({ invoke: vi.fn() }));

vi.mock("@tauri-apps/api/core", () => ({ invoke: shell.invoke }));
vi.mock("@tauri-apps/api/event", () => ({ listen: async () => () => {} }));

const FFMPEG: Tool = {
  id: "ffmpeg",
  name: "ffmpeg",
  version: "9.1",
  purpose: "Reads, shrinks and checks every kind of video.",
  licence: "LGPL-3.0-or-later",
  size: 82_792_900,
  when: "setup",
  state: "missing",
  done: 0,
  problem: null,
};
/** A tool fetched the first time it's asked for: not on the Tools step. */
const LATER: Tool = {
  id: "model",
  name: "A model",
  version: "1",
  purpose: "Fetched when it's asked for.",
  licence: "MIT",
  size: 50_000_000,
  when: "asked",
  state: "missing",
  done: 0,
  problem: null,
};

const READY_FFMPEG: Tool = { ...FFMPEG, state: "ready", done: FFMPEG.size };

/** A first run: setup not done, ffmpeg still to fetch, this PC not tested. */
function firstRun(overrides: Record<string, unknown> = {}) {
  const saved = { settings: { ...SETTINGS, setUp: false } as Settings };
  return fakeEngine({
    "/health": {
      status: "ok",
      version: "0.1.0",
      dataDir: "C:\\Users\\Sam\\AppData\\Local\\Tatami",
      schemaVersion: 1,
    },
    "/settings": () => saved.settings,
    "PUT /settings": (init?: RequestInit) => {
      saved.settings = JSON.parse(String(init?.body)) as Settings;
      return saved.settings;
    },
    "/tools": [FFMPEG],
    "POST /tools/ffmpeg/download": { ...FFMPEG, state: "downloading" },
    "/pc": PC_UNTESTED,
    ...overrides,
  });
}

function renderSetup(engine: EngineStatus = READY) {
  shell.invoke.mockImplementation(async (command: string) =>
    command === "engine_status" ? engine : undefined,
  );
  const queries = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={queries}>
      <EngineProvider>
        <MemoryRouter initialEntries={["/setup"]}>
          <Routes>
            <Route path="/setup" element={<SetupPage />} />
            <Route path="/" element={<p>Shrink</p>} />
          </Routes>
        </MemoryRouter>
      </EngineProvider>
    </QueryClientProvider>,
  );
}

function sent(fetch: ReturnType<typeof firstRun>, method: string, path: string) {
  return fetch.mock.calls.filter(
    ([input, init]) => (init?.method ?? "GET") === method && String(input).endsWith(path),
  );
}

describe("SetupPage", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    shell.invoke.mockReset();
  });

  it("welcomes the owner and downloads ffmpeg", async () => {
    const fetch = firstRun();
    renderSetup();

    expect(screen.getByRole("heading", { name: "Welcome to Tatami" })).toBeInTheDocument();
    expect(await screen.findByText("ffmpeg")).toBeInTheDocument();
    expect(screen.getByText("83 MB · LGPL-3.0-or-later")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Next: This PC" })).toHaveTextContent(
      "Once the tools are here, Tatami tries what this PC can do: a minute or two.",
    );
    expect(screen.queryByRole("button", { name: "Finish" })).toBeNull();
    screen.getByRole("button", { name: "Download" }).click();

    await waitFor(() => expect(sent(fetch, "POST", "/tools/ffmpeg/download")).toHaveLength(1));
  });

  it("fetches every tool Setup needs with one click: ffmpeg and the two small ones", async () => {
    const small = (id: string, name: string): Tool => ({
      ...FFMPEG,
      id,
      name,
      version: "2.3.4",
      purpose: "Keeps a video's extra layer.",
      licence: "MIT",
      size: 1_346_827,
    });
    const fetch = firstRun({
      "/tools": [
        FFMPEG,
        small("dovi-tool", "dovi_tool"),
        small("hdr10plus-tool", "hdr10plus_tool"),
      ],
      "POST /tools/dovi-tool/download": { ...FFMPEG, state: "downloading" },
      "POST /tools/hdr10plus-tool/download": { ...FFMPEG, state: "downloading" },
    });
    renderSetup();

    expect(await screen.findByText("dovi_tool")).toBeInTheDocument();
    expect(screen.getAllByText("1 MB · MIT")).toHaveLength(2);
    screen.getByRole("button", { name: "Download" }).click();

    await waitFor(() => expect(sent(fetch, "POST", "/download")).toHaveLength(3));
    for (const id of ["ffmpeg", "dovi-tool", "hdr10plus-tool"]) {
      expect(sent(fetch, "POST", `/tools/${id}/download`)).toHaveLength(1);
    }
  });

  it("shows how far a download has got", async () => {
    firstRun({ "/tools": [{ ...FFMPEG, state: "downloading", done: 41_396_450 }] });
    renderSetup();

    expect(await screen.findByRole("progressbar", { name: "Downloading ffmpeg" })).toHaveAttribute(
      "aria-valuenow",
      "50",
    );
  });

  it("says why a download failed, and offers to try again", async () => {
    firstRun({
      "/tools": [
        { ...FFMPEG, state: "failed", problem: "The download didn't match its checksum." },
      ],
    });
    renderSetup();

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The download didn't match its checksum.",
    );
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });

  it("tests this PC once ffmpeg is here, showing how far it has got", async () => {
    let testing = false;
    const fetch = firstRun({
      "/tools": [READY_FFMPEG, LATER],
      "/pc": (): Pc =>
        testing
          ? {
              ...PC_UNTESTED,
              testing: true,
              timing: true,
              checking: { step: "encoders", done: 2, total: 7 },
            }
          : PC_UNTESTED,
      "POST /pc/test": () => {
        testing = true;
        return { ...PC_UNTESTED, testing: true, timing: true };
      },
    });
    renderSetup();

    expect(await screen.findByText("ffmpeg")).toBeInTheDocument();
    expect(screen.queryByText("A model")).not.toBeInTheDocument(); // fetched when asked for
    const step = await screen.findByRole("region", { name: "This PC" });
    const progress = await within(step).findByRole("status", { name: "Testing this PC" });
    await waitFor(() => expect(progress).toHaveTextContent("Trying what this PC can do · 3 of 7"));
    expect(within(progress).getByRole("progressbar")).toHaveAttribute("aria-valuenow", "14");
    expect(within(step).getByRole("button", { name: "Finish" })).toBeDisabled();
    expect(sent(fetch, "POST", "/pc/test")).toHaveLength(1);
  });

  it("shows what this PC can do, and finishes, remembering setup is done", async () => {
    const fetch = firstRun({ "/tools": [READY_FFMPEG], "/pc": PC });
    renderSetup();

    const step = await screen.findByRole("region", { name: "This PC" });
    expect(
      await within(step).findByText("NVIDIA GeForce GTX 1660 Super · NVENC"),
    ).toBeInTheDocument();
    expect(within(step).getByRole("list", { name: "What this PC can do" })).toHaveTextContent(
      "Measured on 128 videos",
    );
    const finish = within(step).getByRole("button", { name: "Finish" });
    await waitFor(() => expect(finish).toBeEnabled());
    finish.click();

    expect(await screen.findByText("Shrink")).toBeInTheDocument();
    const [[, put]] = sent(fetch, "PUT", "/settings") as [[unknown, RequestInit]];
    expect(JSON.parse(String(put.body))).toEqual({ ...SETTINGS, setUp: true });
    expect(sent(fetch, "POST", "/pc/test")).toHaveLength(0); // already timed
  });

  it("carries on without a graphics card, saying the processor will do the work", async () => {
    firstRun({ "/tools": [READY_FFMPEG], "/pc": PC_NO_CARD });
    renderSetup();

    expect(
      await screen.findByText(/^There's no graphics card here, so the processor will shrink/),
    ).toHaveTextContent("hours a film");
    expect(screen.getByRole("button", { name: "Finish" })).toBeEnabled();
  });

  it("says when the test couldn't start, and still finishes", async () => {
    firstRun({
      "/tools": [READY_FFMPEG],
      "POST /pc/test": new Response(JSON.stringify({ detail: "Tatami has no ffmpeg yet." }), {
        status: 409,
      }),
    });
    renderSetup();

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Tatami couldn't test this PC: Tatami has no ffmpeg yet.",
    );
    expect(screen.getByRole("button", { name: "Test this PC" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "Finish" })).toBeEnabled();
  });

  it("says when the engine isn't running, and offers to try again", async () => {
    firstRun();
    renderSetup({ state: "failed", message: "It stopped unexpectedly.", details: "" });

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Tatami's engine isn't running. It stopped unexpectedly. Nothing in your folders was touched.",
    );
    screen.getByRole("button", { name: "Try again" }).click();

    expect(shell.invoke).toHaveBeenCalledWith("restart_engine");
  });

  it("says when the engine couldn't answer, and asks again", async () => {
    let asked = 0;
    firstRun({
      "/tools": () => {
        asked += 1;
        return asked === 1 ? new Response("Internal Server Error", { status: 500 }) : [FFMPEG];
      },
    });
    renderSetup();

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Tatami couldn't load this screen. The engine answered 500 to GET /tools.",
    );
    screen.getByRole("button", { name: "Try again" }).click();

    expect(await screen.findByRole("button", { name: "Download" })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});
