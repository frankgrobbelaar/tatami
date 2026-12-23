import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  type Backup,
  type DataSizes,
  EngineProvider,
  type Health,
  type Pc,
  type Tool,
} from "@/lib/engine";
import type { ReadyUpdate } from "@/lib/updates";
import { fakeEngine, PC, PC_NO_CARD, PC_UNTESTED, READY, SETTINGS } from "@/test/engine";
import { SettingsPage } from "./settings-page";

const shell = vi.hoisted(() => ({ invoke: vi.fn() }));

vi.mock("@tauri-apps/api/core", () => ({ invoke: shell.invoke }));
vi.mock("@tauri-apps/api/event", () => ({ listen: async () => () => {} }));

const HEALTH: Health = {
  status: "ok",
  version: "0.1.0",
  dataDir: "C:\\Users\\Sam\\AppData\\Local\\Tatami",
  schemaVersion: 1,
};

const DATA: DataSizes = {
  folder: "C:\\Users\\Sam\\AppData\\Local\\Tatami",
  database: 48_000_000,
  cache: 20_000_000,
  logs: 12_000_000,
  backups: 0,
  tools: 180_000_000,
};

/** A local time `daysAgo` days back, as the engine writes a backup's: "2026-11-22T03:00". */
function stamp(daysAgo: number, time: string): string {
  const day = new Date();
  day.setDate(day.getDate() - daysAgo);
  const date = [day.getFullYear(), day.getMonth() + 1, day.getDate()]
    .map((part) => String(part).padStart(2, "0"))
    .join("-");
  return `${date}T${time}`;
}

function backup(made: string): Backup {
  const [date, time] = made.split("T");
  const name = `tatami ${date} ${time?.replace(":", "")}.db`;
  return { name, made, size: 47_000_000, beforeRestoring: false, fromExport: false, byHand: false };
}

const TONIGHT = backup(stamp(0, "03:00"));
const LAST_NIGHT = backup(stamp(1, "03:00"));

/** This PC with one encoder changed. */
function pcWith(name: string, changed: Partial<Pc["encoders"][number]>, pc: Pc = PC): Pc {
  return {
    ...pc,
    encoders: pc.encoders.map((each) => (each.name === name ? { ...each, ...changed } : each)),
  };
}

function renderSettings(section = "general", shellAnswers = true) {
  if (shellAnswers) {
    shell.invoke.mockImplementation(
      async (command: string, args?: { on?: boolean; look?: string; theme?: string }) => {
        if (command === "engine_status") return READY;
        if (command === "pick_folder") return "D:\\Backups";
        if (command === "start_with_windows") return false;
        if (command === "set_start_with_windows") return args?.on;
        if (command === "keep_in_tray") return false;
        if (command === "set_keep_in_tray") return args?.on;
        if (command === "look") return "windows";
        if (command === "set_look") return args?.look;
        if (command === "theme") return "sumi";
        if (command === "set_theme") return args?.theme;
        return undefined;
      },
    );
  }
  const queries = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={queries}>
      <EngineProvider>
        <MemoryRouter initialEntries={[`/settings/${section}`]}>
          <Routes>
            <Route path="/settings/:section" element={<SettingsPage />} />
          </Routes>
        </MemoryRouter>
      </EngineProvider>
    </QueryClientProvider>,
  );
}

/** The shell's answers when Tatami checks for updates, in turn (the last one repeats): an update,
 * none (null), or why it couldn't check (a string, as the shell's errors are). */
function answerUpdates(answers: (ReadyUpdate | null | string)[]) {
  shell.invoke.mockImplementation((command: string) => {
    if (command === "engine_status") return Promise.resolve(READY);
    if (command !== "prepare_update") return Promise.resolve(undefined);
    const answer = answers.length > 1 ? answers.shift() : answers[0];
    return typeof answer === "string" ? Promise.reject(answer) : Promise.resolve(answer);
  });
}

function checks() {
  return shell.invoke.mock.calls.filter(([command]) => command === "prepare_update").length;
}

function sent(fetch: ReturnType<typeof fakeEngine>, method: string, path: string) {
  return fetch.mock.calls.filter(
    ([input, init]) =>
      (init?.method ?? "GET") === method && new URL(String(input)).pathname === path,
  );
}

function body(fetch: ReturnType<typeof fakeEngine>, method: string, path: string, at = 0): unknown {
  const call = sent(fetch, method, path)[at] as [unknown, RequestInit];
  return JSON.parse(String(call[1].body));
}

/** Whisper, as the engine lists its download: not here yet. */
const WHISPER: Tool = {
  id: "whisper-small",
  name: "Whisper small",
  version: "fp16 36050c4",
  purpose: "Names the language of sound tracks that don't say theirs.",
  licence: "MIT",
  size: 486_233_536,
  when: "asked",
  state: "missing",
  done: 0,
  problem: null,
};

/** An engine whose settings are kept as PUT /settings sends them, as the real one keeps them. */
function keepingEngine(answers: Record<string, unknown> = {}, settings = SETTINGS) {
  let kept = settings;
  return fakeEngine({
    "/pc": PC,
    "/settings": () => kept,
    "PUT /settings": (init: RequestInit | undefined) => {
      kept = JSON.parse(String(init?.body));
      return kept;
    },
    ...answers,
  });
}

describe("SettingsPage", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
    shell.invoke.mockReset();
    delete document.documentElement.dataset.theme;
    sessionStorage.clear();
  });

  it("lists its sections, and says what Settings holds", async () => {
    fakeEngine({ "/settings": SETTINGS });
    renderSettings("general");

    const sections = await screen.findByRole("navigation", { name: "Settings" });
    expect(
      within(sections)
        .getAllByRole("link")
        .map((link) => link.textContent),
    ).toEqual(["General", "Shrinking", "This PC", "Your data", "About"]);
    expect(
      screen.getByText("What holds for the whole PC. Each job's own choices are made on Shrink."),
    ).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "General" })).toBeInTheDocument();
  });

  it("starts Tatami with Windows, waiting in the tray, when asked", async () => {
    fakeEngine({ "/settings": SETTINGS });
    renderSettings("general");

    const start = await screen.findByRole("switch", { name: "Start with Windows" });
    expect(start).toHaveAccessibleDescription(
      "Tatami waits in the tray, so nights run without opening it.",
    );
    await waitFor(() => expect(start).toHaveAttribute("aria-checked", "false"));
    start.click();

    await waitFor(() =>
      expect(shell.invoke).toHaveBeenCalledWith("set_start_with_windows", { on: true }),
    );
    await waitFor(() => expect(start).toHaveAttribute("aria-checked", "true"));
  });

  it("keeps Tatami running in the tray when its window closes, when asked", async () => {
    fakeEngine({ "/settings": SETTINGS });
    renderSettings("general");

    const keep = await screen.findByRole("switch", { name: "Keep running when the window closes" });
    expect(keep).toHaveAccessibleDescription("Closing the window leaves Tatami in the tray.");
    await waitFor(() => expect(keep).toHaveAttribute("aria-checked", "false"));
    keep.click();

    await waitFor(() =>
      expect(shell.invoke).toHaveBeenCalledWith("set_keep_in_tray", { on: true }),
    );
    await waitFor(() => expect(keep).toHaveAttribute("aria-checked", "true"));
    expect(shell.invoke).not.toHaveBeenCalledWith("set_start_with_windows", expect.anything());
  });

  it("tells of a job's end unless asked not to, keeping every other setting", async () => {
    const fetch = keepingEngine();
    renderSettings("general");

    const notify = await screen.findByRole("switch", { name: "Notifications" });
    expect(notify).toHaveAccessibleDescription("When a job ends, or stops and needs you.");
    await waitFor(() => expect(notify).toHaveAttribute("aria-checked", "true"));
    notify.click();

    await waitFor(() => expect(sent(fetch, "PUT", "/settings")).toHaveLength(1));
    expect(body(fetch, "PUT", "/settings")).toEqual({ ...SETTINGS, notifications: false });
    await waitFor(() => expect(notify).toHaveAttribute("aria-checked", "false"));
  });

  it("is light or dark as Windows is, or as the owner picks", async () => {
    fakeEngine({ "/settings": SETTINGS });
    renderSettings("general");

    const looks = await screen.findByRole("radiogroup", { name: "Light or dark" });
    const radio = (name: string) => within(looks).getByRole("radio", { name });
    await waitFor(() => expect(radio("Same as Windows")).toHaveAttribute("aria-checked", "true"));
    radio("Light").click();

    await waitFor(() => expect(shell.invoke).toHaveBeenCalledWith("set_look", { look: "light" }));
    await waitFor(() => expect(radio("Light")).toHaveAttribute("aria-checked", "true"));
    expect(radio("Same as Windows")).toHaveAttribute("aria-checked", "false");
  });

  it("wears the theme the owner picks at once, and keeps it", async () => {
    fakeEngine({ "/settings": SETTINGS });
    renderSettings("general");

    const themes = await screen.findByRole("radiogroup", { name: "Theme" });
    const radio = (name: RegExp) => within(themes).getByRole("radio", { name });
    await waitFor(() => expect(radio(/^Sumi/)).toHaveAttribute("aria-checked", "true"));
    expect(radio(/^Sumi/)).toHaveTextContent("Default");
    expect(themes).toHaveAccessibleDescription(
      "A theme changes the whole look: colours, type and shapes.",
    );
    radio(/^Igusa/).click();

    await waitFor(() => expect(document.documentElement.dataset.theme).toBe("igusa"));
    await waitFor(() => expect(shell.invoke).toHaveBeenCalledWith("set_theme", { theme: "igusa" }));
    await waitFor(() => expect(radio(/^Igusa/)).toHaveAttribute("aria-checked", "true"));
    expect(radio(/^Sumi/)).toHaveAttribute("aria-checked", "false");
    expect(radio(/^Heri/)).toHaveAttribute("aria-checked", "false");
  });

  it("goes back to the theme it keeps when the one picked couldn't be kept", async () => {
    fakeEngine({ "/settings": SETTINGS });
    renderSettings("general");
    const answer = shell.invoke.getMockImplementation();
    shell.invoke.mockImplementation((command: string, args?: unknown) =>
      command === "set_theme"
        ? Promise.reject("Tatami couldn't keep that: the disk is full.")
        : answer?.(command, args),
    );

    const themes = await screen.findByRole("radiogroup", { name: "Theme" });
    const radio = (name: RegExp) => within(themes).getByRole("radio", { name });
    await waitFor(() => expect(radio(/^Sumi/)).toHaveAttribute("aria-checked", "true"));
    radio(/^Heri/).click();

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Tatami couldn't keep that: the disk is full.",
    );
    expect(document.documentElement.dataset.theme).toBe("sumi");
    expect(radio(/^Sumi/)).toHaveAttribute("aria-checked", "true");
    expect(radio(/^Heri/)).toHaveAttribute("aria-checked", "false");
  });

  describe("Shrinking", () => {
    it("shows what every job starts with", async () => {
      keepingEngine();
      renderSettings("shrinking");

      expect(
        await screen.findByText("What every job starts with. Shrink can change them for a job."),
      ).toBeInTheDocument();
      const worker = await screen.findByRole("radiogroup", { name: "What does the work" });
      expect(within(worker).getByRole("radio", { name: "Graphics card" })).toHaveAttribute(
        "aria-checked",
        "true",
      );
      expect(worker).toHaveAccessibleDescription(
        "NVIDIA GeForce GTX 1660 Super, found by the PC check. The processor is much slower.",
      );
      expect(screen.getByRole("textbox", { name: "Nights start at" })).toHaveValue("23:00");
      expect(screen.getByRole("textbox", { name: "Nights end at" })).toHaveValue("07:00");
      expect(screen.getByRole("switch", { name: "Keep the PC awake" })).toBeChecked();
      expect(screen.getByRole("switch", { name: "Low priority" })).toBeChecked();
      expect(screen.getByRole("combobox", { name: "The least saving worth it" })).toHaveValue("10");
      expect(screen.getByRole("radiogroup", { name: "Replaced originals" })).toBeInTheDocument();
      const quality = screen.getByRole("combobox", { name: "Quality" });
      expect(quality).toHaveDisplayValue("Looks the same");
      expect(quality).toHaveAccessibleDescription(
        "The smallest copy VMAF scores as looking the same, at its worst moments too.",
      );
      expect(screen.getByRole("radiogroup", { name: "Format" })).toHaveAccessibleDescription(
        "HEVC plays everywhere. AV1 is smaller, but this PC makes it on the processor: hours a film.",
      );
    });

    it("keeps each choice with every other setting", async () => {
      const fetch = keepingEngine();
      renderSettings("shrinking");

      const originals = await screen.findByRole("radiogroup", { name: "Replaced originals" });
      within(originals).getByRole("radio", { name: "Delete once checked" }).click();
      await waitFor(() => expect(sent(fetch, "PUT", "/settings")).toHaveLength(1));
      fireEvent.change(screen.getByRole("combobox", { name: "Quality" }), {
        target: { value: "closer" },
      });
      fireEvent.change(screen.getByRole("combobox", { name: "The least saving worth it" }), {
        target: { value: "20" },
      });
      screen.getByRole("switch", { name: "Low priority" }).click();

      await waitFor(() => expect(sent(fetch, "PUT", "/settings")).toHaveLength(4));
      expect(body(fetch, "PUT", "/settings", 3)).toEqual({
        ...SETTINGS,
        originals: "delete",
        quality: "closer",
        leastSaving: 20,
        lowPriority: false,
      });
      expect(screen.getByRole("combobox", { name: "Quality" })).toHaveAccessibleDescription(
        "A copy VMAF scores closer still to the original, at its worst moments too: a little bigger.",
      );
    });

    it("names sound tracks that have no language once asked, fetching Whisper", async () => {
      const fetch = keepingEngine({
        "/tools": [WHISPER],
        "POST /tools/whisper-small/download": { ...WHISPER, state: "downloading" },
      });
      renderSettings("shrinking");

      const naming = await screen.findByRole("switch", {
        name: "Name sound tracks that have no language",
      });
      expect(naming).not.toBeChecked();
      expect(naming).toHaveAccessibleDescription(
        "For Only these languages: Whisper listens to a little of each such track on this PC and names its language. It downloads once.",
      );
      expect(await screen.findByText(/Whisper small, 486 MB/)).toHaveTextContent(
        "Whisper small, 486 MB, downloaded once this is on",
      );
      naming.click();

      await waitFor(() =>
        expect(sent(fetch, "POST", "/tools/whisper-small/download")).toHaveLength(1),
      );
      await waitFor(() => expect(sent(fetch, "PUT", "/settings")).toHaveLength(1));
      expect(body(fetch, "PUT", "/settings")).toEqual({ ...SETTINGS, nameLanguages: true });
    });

    it("says how far Whisper's download has got, and why it didn't come, with Try again", async () => {
      const fetch = keepingEngine(
        {
          "/tools": [
            { ...WHISPER, state: "failed", problem: "Tatami couldn't download Whisper small." },
          ],
          "POST /tools/whisper-small/download": { ...WHISPER, state: "downloading" },
        },
        { ...SETTINGS, nameLanguages: true },
      );
      renderSettings("shrinking");

      expect(await screen.findByRole("alert")).toHaveTextContent(
        "Tatami couldn't download Whisper small.",
      );
      screen.getByRole("button", { name: "Try again" }).click();
      await waitFor(() =>
        expect(sent(fetch, "POST", "/tools/whisper-small/download")).toHaveLength(1),
      );
    });

    it("says Whisper is here, or how much of it has come", async () => {
      keepingEngine(
        { "/tools": [{ ...WHISPER, state: "downloading", done: WHISPER.size / 2 }] },
        { ...SETTINGS, nameLanguages: true },
      );
      renderSettings("shrinking");

      expect(await screen.findByText(/Whisper small/)).toHaveTextContent(
        "Whisper small, 486 MB, downloading: 50%",
      );
    });

    it("reads a night's hours however they're typed, and says when one isn't a time", async () => {
      const fetch = keepingEngine();
      renderSettings("shrinking");

      const start = await screen.findByRole("textbox", { name: "Nights start at" });
      fireEvent.change(start, { target: { value: "2230" } });
      fireEvent.blur(start);
      await waitFor(() => expect(sent(fetch, "PUT", "/settings")).toHaveLength(1));
      expect(body(fetch, "PUT", "/settings")).toEqual({ ...SETTINGS, nightStart: "22:30" });
      expect(start).toHaveValue("22:30");

      const end = screen.getByRole("textbox", { name: "Nights end at" });
      fireEvent.change(end, { target: { value: "half six" } });
      fireEvent.keyDown(end, { key: "Enter" });
      expect(await screen.findByRole("alert")).toHaveTextContent(
        "“half six” isn't a time Tatami can read. Write it as 23:00.",
      );
      expect(end).toHaveValue("07:00");
      expect(sent(fetch, "PUT", "/settings")).toHaveLength(1);

      fireEvent.keyDown(end, { key: "ArrowUp" });
      expect(end).toHaveValue("07:30");
      fireEvent.keyDown(end, { key: "Enter" });
      await waitFor(() => expect(sent(fetch, "PUT", "/settings")).toHaveLength(2));
      expect(body(fetch, "PUT", "/settings", 1)).toEqual({
        ...SETTINGS,
        nightStart: "22:30",
        nightEnd: "07:30",
      });
      expect(screen.queryByRole("alert")).toBeNull();
    });

    it("has the processor make AV1 when it does the work", async () => {
      keepingEngine({}, { ...SETTINGS, worker: "processor" });
      renderSettings("shrinking");

      const format = await screen.findByRole("radiogroup", { name: "Format" });
      expect(within(format).getByRole("radio", { name: "HEVC" })).toBeDisabled();
      expect(within(format).getByRole("radio", { name: "Smallest (AV1)" })).toHaveAttribute(
        "aria-checked",
        "true",
      );
      expect(format).toHaveAccessibleDescription(
        "HEVC needs the graphics card, so the processor makes AV1: smaller, but hours a film.",
      );
    });

    it("has the processor do the work on a PC whose card can't make HEVC 10-bit", async () => {
      const cant = pcWith("hevc_nvenc", { works: false, hourOf1080p: null, measuredOn: 0 });
      keepingEngine({ "/pc": cant });
      renderSettings("shrinking");

      const worker = await screen.findByRole("radiogroup", { name: "What does the work" });
      await waitFor(() =>
        expect(within(worker).getByRole("radio", { name: "Graphics card" })).toBeDisabled(),
      );
      expect(within(worker).getByRole("radio", { name: "Processor" })).toHaveAttribute(
        "aria-checked",
        "true",
      );
      expect(worker).toHaveAccessibleDescription(
        "The NVIDIA GeForce GTX 1660 Super can't make HEVC 10-bit, so the processor does the work, more slowly.",
      );
      expect(
        within(screen.getByRole("radiogroup", { name: "Format" })).getByRole("radio", {
          name: "HEVC",
        }),
      ).toBeDisabled();
    });

    it("says so on a PC with no graphics card", async () => {
      keepingEngine({ "/pc": PC_NO_CARD });
      renderSettings("shrinking");

      expect(
        await screen.findByText(
          "No graphics card here, so the processor does the work, more slowly.",
        ),
      ).toBeInTheDocument();
    });

    it("says when the card makes AV1 too", async () => {
      keepingEngine({ "/pc": pcWith("av1_nvenc", { works: true, hourOf1080p: 380 }) });
      renderSettings("shrinking");

      expect(
        await screen.findByText(
          "HEVC plays everywhere. AV1 is smaller, and this PC's graphics card makes it too.",
        ),
      ).toBeInTheDocument();
    });
  });

  describe("This PC", () => {
    it("shows each way this PC can shrink a video, with this PC's own times", async () => {
      fakeEngine({ "/pc": PC });
      renderSettings("pc");

      expect(
        await screen.findByText(
          "Tried when Tatami was set up, and timed on every video since: the times are this PC's own.",
        ),
      ).toBeInTheDocument();
      const rows = within(await screen.findByRole("list", { name: "What this PC can do" }))
        .getAllByRole("listitem")
        .map((row) => row.textContent);
      expect(rows).toEqual([
        "HEVC 10-bit on the graphics cardNVIDIA GeForce GTX 1660 Super · NVENCWorksAn hour of 1080p in about 7 minMeasured on 128 videos",
        "AV1 on the graphics cardNewer cards have it. This one doesn't.Not on this card",
        "AV1 on the processorSVT-AV1, on all 6 cores · the slow way, for SmallestWorks, slowlyAn hour of 1080p in about 1 h 40A guess until a first video is done",
      ]);
      expect(
        screen.getByText("Also looked for AMD and Intel graphics: none on this PC."),
      ).toBeInTheDocument();
    });

    it("tests this PC again when asked, showing how far it has got", async () => {
      let testing = false;
      const fetch = fakeEngine({
        "/pc": () =>
          testing
            ? {
                ...PC,
                testing: true,
                timing: true,
                checking: { step: "timing", done: 1, total: 3 },
              }
            : PC,
        "POST /pc/test": () => {
          testing = true;
          return {
            ...PC,
            testing: true,
            timing: true,
            checking: { step: "encoders", done: 0, total: 7 },
          };
        },
      });
      renderSettings("pc");

      const again = await screen.findByRole("button", { name: "Test again" });
      await waitFor(() => expect(again).toBeEnabled());
      again.click();

      const progress = await screen.findByRole("status", { name: "Testing this PC" });
      expect(progress).toHaveTextContent("Timing what works · 2 of 3");
      expect(within(progress).getByRole("progressbar")).toHaveAttribute("aria-valuenow", "67");
      expect(screen.getByRole("button", { name: "Test again" })).toBeDisabled();
      expect(sent(fetch, "POST", "/pc/test")).toHaveLength(1);
    });

    it("says what an encoder said when it didn't start", async () => {
      fakeEngine({
        "/pc": pcWith("libsvtav1", {
          works: false,
          problem: "Svt[error]: Instance 1: unsupported processor",
          hourOf1080p: null,
        }),
      });
      renderSettings("pc");

      const row = (await screen.findByText("AV1 on the processor")).closest("li");
      expect(row).toHaveTextContent("Didn't start");
      expect(row).toHaveTextContent("SVT-AV1 said: Svt[error]: Instance 1: unsupported processor");
    });

    it("says what hasn't been tested yet, and offers the test", async () => {
      fakeEngine({ "/pc": PC_UNTESTED });
      renderSettings("pc");

      expect(await screen.findByRole("button", { name: "Test this PC" })).toBeEnabled();
      expect(screen.getAllByText("Not tested yet")).toHaveLength(3);
    });

    it("says when there's no graphics card", async () => {
      fakeEngine({ "/pc": PC_NO_CARD });
      renderSettings("pc");

      const row = (await screen.findByText("No graphics card found")).closest("li");
      expect(row).toHaveTextContent("HEVC 10-bit on the graphics card");
      expect(row).toHaveTextContent("Not on this PC");
      expect(
        screen.getByText("Looked for NVIDIA, AMD and Intel graphics: none on this PC."),
      ).toBeInTheDocument();
      expect(screen.getByText(/what shrinks every video here/)).toBeInTheDocument();
    });
  });

  describe("Your data", () => {
    it("shows where the records live and how big they are, and opens the folder", async () => {
      fakeEngine({ "/data": DATA, "/backups": { backups: [], restored: null } });
      renderSettings("data");

      expect(await screen.findByText(DATA.folder)).toBeInTheDocument();
      expect(screen.getByText("48 MB")).toBeInTheDocument();
      screen.getByRole("button", { name: "Open folder" }).click();

      await waitFor(() =>
        expect(shell.invoke).toHaveBeenCalledWith("open_folder", { path: DATA.folder }),
      );
    });

    it("exports everything to a folder the owner picks", async () => {
      const fetch = fakeEngine({
        "/data": DATA,
        "/backups": { backups: [], restored: null },
        "POST /export": { path: "D:\\Backups\\Tatami export 2026-11-22.zip", size: 912_000_000 },
      });
      renderSettings("data");

      expect(
        await screen.findByText(
          "One zip with the records, the settings and a list of what's in it.",
        ),
      ).toBeInTheDocument();
      screen.getByRole("button", { name: "Export…" }).click();

      expect(
        await screen.findByText("D:\\Backups\\Tatami export 2026-11-22.zip"),
      ).toBeInTheDocument();
      expect(screen.getByText("912 MB")).toBeInTheDocument();
      expect(body(fetch, "POST", "/export")).toEqual({ folder: "D:\\Backups" });
      screen.getByRole("button", { name: "Show in folder" }).click();
      await waitFor(() =>
        expect(shell.invoke).toHaveBeenCalledWith("show_in_folder", {
          path: "D:\\Backups\\Tatami export 2026-11-22.zip",
        }),
      );
    });

    it("keeps finished jobs till they're cleared, or as long as the owner picks", async () => {
      const fetch = keepingEngine({ "/data": DATA, "/backups": { backups: [], restored: null } });
      renderSettings("data");

      const keep = await screen.findByRole("combobox", { name: "Finished jobs" });
      await waitFor(() => expect(keep).toHaveValue("forever"));
      expect(keep).toHaveAccessibleDescription(
        "Kept till you clear them. Your videos never change, and a job whose originals are still kept stays, so they can be put back.",
      );
      fireEvent.change(keep, { target: { value: "30" } });

      await waitFor(() => expect(sent(fetch, "PUT", "/settings")).toHaveLength(1));
      expect(body(fetch, "PUT", "/settings")).toEqual({ ...SETTINGS, historyDays: 30 });
      await waitFor(() =>
        expect(keep).toHaveAccessibleDescription(
          "Each day, jobs that ended more than 30 days ago are forgotten. Your videos never change, and a job whose originals are still kept stays, so they can be put back.",
        ),
      );
    });

    it("clears finished jobs once asked, keeping the latest if the owner likes", async () => {
      const fetch = fakeEngine({
        "/data": DATA,
        "/backups": { backups: [], restored: null },
        "POST /jobs/clear": { forgotten: 3 },
      });
      renderSettings("data");

      (await screen.findByRole("button", { name: "Clear…" })).click();
      const card = await screen.findByRole("dialog", { name: "Clear finished jobs?" });
      const kept = within(card).getByRole("radiogroup", { name: "Keep" });
      expect(within(kept).getByRole("radio", { name: "7 days" })).toHaveAttribute(
        "aria-checked",
        "true",
      );
      expect(within(card).getByRole("button", { name: "Clear the rest" })).toBeInTheDocument();
      within(kept).getByRole("radio", { name: "None" }).click();
      (await within(card).findByRole("button", { name: "Clear them all" })).click();

      expect(
        await screen.findByText("3 jobs forgotten. Your videos stay as they are."),
      ).toBeInTheDocument();
      expect(body(fetch, "POST", "/jobs/clear")).toEqual({ keep: "none" });
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });

    it("says when there was nothing to clear", async () => {
      fakeEngine({
        "/data": DATA,
        "/backups": { backups: [], restored: null },
        "POST /jobs/clear": { forgotten: 0 },
      });
      renderSettings("data");

      (await screen.findByRole("button", { name: "Clear…" })).click();
      const card = await screen.findByRole("dialog", { name: "Clear finished jobs?" });
      within(card).getByRole("button", { name: "Clear the rest" }).click();

      expect(
        await screen.findByText(
          "There was nothing to clear: what's left is newer, or its originals are still kept.",
        ),
      ).toBeInTheDocument();
    });

    it("says how many backups are kept and when the newest was made", async () => {
      fakeEngine({ "/data": DATA, "/backups": { backups: [TONIGHT, LAST_NIGHT], restored: null } });
      renderSettings("data");

      expect(
        await screen.findByText(/^The last 7 are kept\. Newest: last night at/),
      ).toHaveTextContent(/^The last 7 are kept\. Newest: last night at 03:00\.$/);
    });

    it("says when no backup has been made yet", async () => {
      fakeEngine({ "/data": DATA, "/backups": { backups: [], restored: null } });
      renderSettings("data");

      expect(await screen.findByText(/^The last 7 are kept\. The first/)).toHaveTextContent(
        /^The last 7 are kept\. The first is made tonight at 03:00\.$/,
      );
    });

    it("makes a backup now, from Restore", async () => {
      const fetch = fakeEngine({
        "/data": DATA,
        "/backups": { backups: [TONIGHT, LAST_NIGHT], restored: null },
        "POST /backups": backup(stamp(0, "14:12")),
      });
      renderSettings("data");

      (await screen.findByRole("button", { name: "Restore…" })).click();
      within(await screen.findByRole("dialog"))
        .getByRole("button", { name: "Back up now" })
        .click();

      await waitFor(() => expect(sent(fetch, "POST", "/backups")).toHaveLength(1));
    });

    it("restores the backup the owner picks, as the engine starts again", async () => {
      const restore = `/backups/${encodeURIComponent(LAST_NIGHT.name)}/restore`;
      const fetch = fakeEngine({
        "/data": DATA,
        "/backups": { backups: [TONIGHT, LAST_NIGHT], restored: null },
        [`POST ${restore}`]: null,
      });
      renderSettings("data");

      (await screen.findByRole("button", { name: "Restore…" })).click();
      const card = await screen.findByRole("dialog", { name: "Restore your records" });
      within(card)
        .getByRole("radio", { name: /Yesterday 03:00/ })
        .click();
      const go = within(card).getByRole("button", { name: "Restore it" });
      await waitFor(() => expect(go).toBeEnabled());
      go.click();

      await waitFor(() => expect(sent(fetch, "POST", restore)).toHaveLength(1));
      await waitFor(() => expect(shell.invoke).toHaveBeenCalledWith("restart_engine"));
      expect(
        await screen.findByText(/^Tatami is starting again to restore the backup from yesterday/),
      ).toBeInTheDocument();
      expect(screen.queryByRole("dialog")).toBeNull();
    });

    it("opens Restore with nothing chosen, each time", async () => {
      fakeEngine({ "/data": DATA, "/backups": { backups: [TONIGHT, LAST_NIGHT], restored: null } });
      renderSettings("data");

      (await screen.findByRole("button", { name: "Restore…" })).click();
      let card = await screen.findByRole("dialog", { name: "Restore your records" });
      within(card)
        .getByRole("radio", { name: /Yesterday 03:00/ })
        .click();
      await waitFor(() =>
        expect(within(card).getByRole("button", { name: "Restore it" })).toBeEnabled(),
      );
      within(card).getByRole("button", { name: "Cancel" }).click();
      await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());

      screen.getByRole("button", { name: "Restore…" }).click();
      card = await screen.findByRole("dialog", { name: "Restore your records" });
      expect(within(card).getByRole("button", { name: "Restore it" })).toBeDisabled();
      expect(within(card).getByRole("radio", { name: /Yesterday 03:00/ })).toHaveAttribute(
        "aria-checked",
        "false",
      );
    });

    it("imports an export once asked, as the engine starts again", async () => {
      shell.invoke.mockImplementation(async (command: string) => {
        if (command === "engine_status") return READY;
        if (command === "pick_export") return "D:\\Backups\\Tatami export 2026-11-21.zip";
        return undefined;
      });
      const fetch = fakeEngine({
        "/data": DATA,
        "/backups": { backups: [TONIGHT], restored: null },
        "POST /backups/import": null,
      });
      renderSettings("data", false);

      (await screen.findByRole("button", { name: "Restore…" })).click();
      const card = await screen.findByRole("dialog");
      within(card).getByRole("button", { name: "Choose an export…" }).click();
      expect(
        await within(card).findByRole("radio", {
          name: "Tatami export 2026-11-21.zip · an export",
        }),
      ).toHaveAttribute("aria-checked", "true");
      expect(card).toHaveTextContent("Tatami's records become the export's, your settings too.");
      within(card).getByRole("button", { name: "Import it" }).click();

      await waitFor(() => expect(shell.invoke).toHaveBeenCalledWith("restart_engine"));
      expect(body(fetch, "POST", "/backups/import")).toEqual({
        path: "D:\\Backups\\Tatami export 2026-11-21.zip",
      });
      expect(
        await screen.findByText("Tatami is starting again to import Tatami export 2026-11-21.zip."),
      ).toBeInTheDocument();
    });

    it("says what kind each backup is", async () => {
      const byHand = { ...backup(stamp(0, "14:12")), byHand: true };
      const imported = `tatami ${stamp(0, "14:20").replace("T", " ").replace(":", "")} from an export (2).db`;
      fakeEngine({
        "/data": DATA,
        "/backups": {
          backups: [byHand, TONIGHT],
          restored: { name: imported, at: new Date().toISOString(), problem: null },
        },
      });
      renderSettings("data");

      expect(await screen.findByText("Imported the export.")).toBeInTheDocument();
      screen.getByRole("button", { name: "Restore…" }).click();
      expect(
        await screen.findByRole("radio", { name: "Today 14:12 · by hand, 47 MB" }),
      ).toBeInTheDocument();
      expect(screen.getByRole("radio", { name: "Today 03:00, 47 MB" })).toBeInTheDocument();
    });

    it("says how today's restore went", async () => {
      fakeEngine({
        "/data": DATA,
        "/backups": {
          backups: [TONIGHT, LAST_NIGHT],
          restored: { name: LAST_NIGHT.name, at: new Date().toISOString(), problem: null },
        },
      });
      renderSettings("data");

      expect(
        await screen.findByText("Restored the backup from yesterday 03:00."),
      ).toBeInTheDocument();
    });
  });

  describe("About", () => {
    it("says which Tatami this is, what's inside it, and what it's for", async () => {
      fakeEngine({
        "/health": HEALTH,
        "/tools": [
          {
            id: "ffmpeg",
            name: "ffmpeg",
            version: "9.1",
            purpose: "",
            licence: "LGPL-3.0-or-later",
            size: 1,
            done: 0,
            state: "ready",
            problem: null,
            when: "setup",
          },
        ],
      });
      renderSettings("about");

      expect(await screen.findByText("0.1.0")).toBeInTheDocument();
      expect(screen.getByText("Checked in installed copies of Tatami")).toBeInTheDocument();
      expect(await screen.findByText("9.1")).toBeInTheDocument();
      for (const words of [
        "Reads, shrinks and checks every video. Downloaded in Setup.",
        "Scores each copy the way people see video, so only one that looks the same replaces anything.",
        "Makes AV1 on the processor.",
        "LGPL-3.0-or-later",
        "BSD-2-Clause-Patent",
        "BSD-3-Clause-Clear",
        "For videos you have the right to keep. Everything happens on this PC: nothing is uploaded.",
      ]) {
        expect(screen.getByText(words)).toBeInTheDocument();
      }
    });

    it("opens the downloads page, and the third-party notices", async () => {
      fakeEngine({ "/health": HEALTH });
      renderSettings("about");

      (await screen.findByRole("button", { name: "Every version" })).click();
      expect(shell.invoke).toHaveBeenCalledWith("open_downloads_page");
      screen.getByRole("button", { name: "Third-party notices" }).click();
      expect(shell.invoke).toHaveBeenCalledWith("open_notices");
    });

    it("says when the notices can't be opened", async () => {
      fakeEngine({ "/health": HEALTH });
      renderSettings("about");
      const answer = shell.invoke.getMockImplementation();
      shell.invoke.mockImplementation((command: string, args?: unknown) =>
        command === "open_notices"
          ? Promise.reject("THIRD-PARTY-NOTICES.txt comes with installed copies of Tatami.")
          : answer?.(command, args),
      );

      (await screen.findByRole("button", { name: "Third-party notices" })).click();

      expect(await screen.findByRole("alert")).toHaveTextContent(
        "THIRD-PARTY-NOTICES.txt comes with installed copies of Tatami.",
      );
    });

    it("checks for a new version when asked, and installs the one it finds", async () => {
      vi.stubEnv("PROD", true); // only installed copies check for updates
      answerUpdates([null, { version: "0.3.0", notes: "- Check for a new version." }]);
      fakeEngine({ "/health": HEALTH });
      renderSettings("about", false);

      expect(await screen.findByText("Up to date · checked today")).toBeInTheDocument();
      expect(await screen.findByText("0.1.0")).toBeInTheDocument();
      screen.getByRole("button", { name: "Check now" }).click();

      expect(await screen.findByText("Tatami 0.3.0 is ready to install")).toBeInTheDocument();
      expect(checks()).toBe(2);
      expect(screen.queryByRole("button", { name: "Check now" })).toBeNull();
      screen.getByRole("button", { name: "Restart and update" }).click();

      await waitFor(() => expect(shell.invoke).toHaveBeenCalledWith("install_update"));
    });

    it("says why it couldn't check, and checks again when asked", async () => {
      vi.stubEnv("PROD", true);
      answerUpdates(["error sending request", null]);
      fakeEngine({ "/health": HEALTH });
      renderSettings("about", false);

      expect(
        await screen.findByText("Can't check right now: error sending request"),
      ).toBeInTheDocument();
      screen.getByRole("button", { name: "Check now" }).click();

      expect(await screen.findByText("Up to date · checked today")).toBeInTheDocument();
    });

    it("leaves checking for updates to installed copies", async () => {
      fakeEngine({ "/health": HEALTH });
      renderSettings("about");

      expect(await screen.findByText("Checked in installed copies of Tatami")).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "Check now" })).toBeNull();
      expect(checks()).toBe(0);
    });
  });

  it("takes Updates, which moved, to About", async () => {
    fakeEngine({ "/health": HEALTH });
    renderSettings("updates");

    expect(await screen.findByRole("heading", { level: 2, name: "About" })).toBeInTheDocument();
  });

  it("takes an unknown section to the first", async () => {
    fakeEngine({ "/settings": SETTINGS });
    renderSettings("nowhere");

    expect(await screen.findByRole("switch", { name: "Start with Windows" })).toBeInTheDocument();
  });
});
