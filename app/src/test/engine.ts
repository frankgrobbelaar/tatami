import { vi } from "vitest";
import type { Backups, DataSizes, Encoder, EngineStatus, Pc, Settings } from "@/lib/engine";

/** The engine as tests see it: ready, on a made-up address. */
export const READY: EngineStatus = {
  state: "ready",
  url: "http://127.0.0.1:5000",
  token: "secret",
};

/** The engine's settings as they start, setup done. */
export const SETTINGS: Settings = {
  setUp: true,
  worker: "card",
  nightStart: "23:00",
  nightEnd: "07:00",
  keepAwake: true,
  lowPriority: true,
  leastSaving: 10,
  originals: "keep",
  quality: "same",
  format: "hevc",
  nameLanguages: false,
  notifications: true,
  historyDays: null,
};

/** One of the encoders the engine knows, as tried on this PC: it works, and has been timed. */
function encoder(name: string, wanted: Partial<Encoder>): Encoder {
  return {
    name,
    label: name,
    format: "hevc",
    place: "card",
    works: true,
    problem: null,
    hdr10: true,
    fps: 240,
    realtime: 10,
    hourOf1080p: 430,
    measuredOn: 0,
    ...wanted,
  };
}

/**
 * A PC as the Settings board draws it: an NVIDIA card that makes HEVC 10-bit but not AV1, six
 * cores making AV1 slowly, and no AMD or Intel graphics. Checked and timed, HEVC measured on
 * 128 videos.
 */
export const PC: Pc = {
  card: {
    name: "NVIDIA GeForce GTX 1660 Super",
    maker: "nvidia",
    memory: 6 * 1024 ** 3,
    integrated: false,
    driver: "621.47",
  },
  processor: "Intel Core i5-9600K",
  cores: 6,
  memory: 24 * 1024 ** 3,
  checkedAt: "2026-12-21T21:40:00",
  timedAt: "2026-12-21T21:41:00",
  testing: false,
  timing: false,
  checking: null,
  encoders: [
    encoder("hevc_nvenc", { label: "NVIDIA's encoder (NVENC)", measuredOn: 128 }),
    ...["av1_nvenc", "hevc_amf", "hevc_qsv", "av1_amf", "av1_qsv"].map((name) =>
      encoder(name, {
        label: name.endsWith("nvenc")
          ? "NVIDIA's encoder (NVENC)"
          : name.endsWith("amf")
            ? "AMD's encoder (AMF)"
            : "Intel Quick Sync",
        format: name.startsWith("av1") ? "av1" : "hevc",
        works: false,
        problem: "No capable devices found",
        hdr10: null,
        fps: null,
        realtime: null,
        hourOf1080p: null,
      }),
    ),
    encoder("libsvtav1", {
      label: "SVT-AV1 on the processor",
      format: "av1",
      place: "processor",
      fps: 29,
      realtime: 1.2,
      hourOf1080p: 6000,
    }),
  ],
  chosen: { hevc: "hevc_nvenc", av1: "libsvtav1" },
  decodeFps: 600,
  vmafFps: 90,
};

/** A PC with no graphics card: none of the card's encoders start, and the processor does it all. */
export const PC_NO_CARD: Pc = {
  ...PC,
  card: null,
  encoders: PC.encoders.map((each) =>
    each.place === "card"
      ? { ...each, works: false, problem: "No capable devices found", hourOf1080p: null }
      : each,
  ),
  chosen: { hevc: null, av1: "libsvtav1" },
};

/** A PC Tatami hasn't tested yet, as at Setup's last step. */
export const PC_UNTESTED: Pc = {
  ...PC,
  checkedAt: null,
  timedAt: null,
  encoders: PC.encoders.map((each) => ({
    ...each,
    works: null,
    problem: null,
    hdr10: null,
    fps: null,
    realtime: null,
    hourOf1080p: null,
    measuredOn: 0,
  })),
  chosen: { hevc: null, av1: null },
  decodeFps: null,
  vmafFps: null,
};

/** A data folder with a little of everything in it. */
export const DATA: DataSizes = {
  folder: "C:\\Users\\Sam\\AppData\\Local\\Tatami",
  database: 6.2e6,
  cache: 0,
  logs: 64 * 1024,
  backups: 12 * 1024 ** 2,
  tools: 168 * 1024 ** 2,
};

export const NO_BACKUPS: Backups = { backups: [], restored: null };

type Answer = unknown | ((init: RequestInit | undefined, url: URL) => unknown);

/**
 * Stands in for the engine's HTTP API: `answers` maps "GET /tools" (or just "/tools" for GET) to
 * the JSON to send back, or to a function of the request (its init and address, query and all).
 * Anything else gets a 404.
 */
export function fakeEngine(answers: Record<string, Answer>) {
  const fetch = vi.fn<typeof globalThis.fetch>(async (input, init) => {
    const url = new URL(input instanceof Request ? input.url : String(input));
    const method = init?.method ?? "GET";
    // An answer of null is a 204, so it's looked for by its key: `??` would pass it over.
    const asked = `${method} ${url.pathname}`;
    const key = asked in answers ? asked : method === "GET" ? url.pathname : null;
    const answer = key !== null && key in answers ? answers[key] : undefined;
    if (answer === undefined) return Response.json({ detail: "Not found" }, { status: 404 });
    const body =
      typeof answer === "function"
        ? (answer as (init: RequestInit | undefined, url: URL) => unknown)(init, url)
        : answer;
    if (body instanceof Response) return body;
    return body === null ? new Response(null, { status: 204 }) : Response.json(body);
  });
  vi.stubGlobal("fetch", fetch);
  return fetch;
}
