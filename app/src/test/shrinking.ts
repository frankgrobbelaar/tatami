/**
 * Made-up shrinking for tests and pictures, as the boards draw it: what's added to Shrink, the
 * choices, the plan, and the jobs. Every name is made up. Times are built where the PC is, so the
 * words come out the same in any time zone: Shrink's scene is Monday 21 December 2026 at 14:10,
 * Jobs' a little after 01:30 on the Wednesday, two nights into a job started on Monday night.
 */
import type {
  Choices,
  FileCard,
  FolderNode,
  JobDetail,
  JobNow,
  JobSummary,
  Jobs,
  Night,
  Plan,
  Sources,
  Tree,
  VideoNode,
} from "@/lib/engine";

const GB = 1e9;
const TB = 1e12;

/** A moment in December 2026 where the PC is, as the engine writes it. */
export const at = (day: number, hour: number, minute: number) =>
  new Date(2026, 11, day, hour, minute).toISOString();

/** Shrink's moment: Monday 21 December 2026, 14:10. */
export const SHRINK_NOW = new Date(2026, 11, 21, 14, 10);
/** Jobs' moment: Wednesday 23 December 2026, 01:34, in the job's second night. */
export const JOBS_NOW = new Date(2026, 11, 23, 1, 34);

export const CHOICES: Choices = {
  to: "replace",
  originals: "delete",
  folder: null,
  quality: "same",
  format: "hevc",
  languages: null,
};

export function folder(
  change: Partial<FolderNode> & Pick<FolderNode, "path" | "name">,
): FolderNode {
  return {
    kind: "folder",
    videos: 0,
    bytes: 0,
    ticked: 0,
    tickedBytes: 0,
    tick: "none",
    connected: true,
    found: true,
    reading: false,
    ...change,
  };
}

export function video(change: Partial<VideoNode> & Pick<VideoNode, "path" | "name">): VideoNode {
  return {
    kind: "video",
    bytes: 4 * GB,
    label: "H.264 · 1080p",
    state: "worth",
    reason: null,
    ticked: true,
    ...change,
  };
}

export const VIDEOS = folder({
  path: "D:\\Videos",
  name: "D:\\Videos",
  videos: 312,
  bytes: 2.31 * TB,
  ticked: 288,
  tickedBytes: 2.2 * TB,
  tick: "some",
});

export const PHONE = folder({
  path: "F:\\Phone",
  name: "F:\\Phone",
  videos: 24,
  bytes: 210 * GB,
  ticked: 24,
  tickedBytes: 210 * GB,
  tick: "all",
});

export const SOURCES: Sources = {
  roots: [VIDEOS, PHONE],
  videos: 336,
  ticked: 312,
  tickedBytes: 2.41 * TB,
  leftAlone: 24,
  alreadySmall: 24,
  reading: false,
};

export const NO_SOURCES: Sources = {
  roots: [],
  videos: 0,
  ticked: 0,
  tickedBytes: 0,
  leftAlone: 0,
  alreadySmall: 0,
  reading: false,
};

export const CONCERTS = folder({
  path: "D:\\Videos\\Concerts",
  name: "Concerts",
  videos: 40,
  bytes: 1.7 * TB,
  ticked: 39,
  tickedBytes: 1.6 * TB,
  tick: "some",
});

export const HOLIDAYS = folder({
  path: "D:\\Videos\\Holidays",
  name: "Holidays",
  videos: 272,
  bytes: 640 * GB,
  ticked: 249,
  tickedBytes: 610 * GB,
  tick: "some",
});

export const CONCERT = video({
  path: "D:\\Videos\\Concerts\\Concert 2018.mkv",
  name: "Concert 2018.mkv",
  bytes: 38.2 * GB,
});

export const SMALL = video({
  path: "D:\\Videos\\Concerts\\Concert 2023.mkv",
  name: "Concert 2023.mkv",
  bytes: 4.1 * GB,
  label: "HEVC · 1080p",
  state: "small",
  reason: "Already small: it's HEVC.",
  ticked: false,
});

/** Videos left alone as a copy couldn't keep all they hold, each with the engine's own words. */
export const LEFT_ALONE: VideoNode[] = [
  [
    "Beach.mkv",
    "It's an MP4 inside, though it's named .mkv: rename it to .mp4 for Tatami to shrink it.",
  ],
  ["Picnic.mkv", "It has a cover picture inside, which a .mkv copy couldn't keep as a cover."],
  ["Snow day.mp4", "A .mp4 copy would turn on its subtitles, which are off unless they're chosen."],
  ["Summer by the sea, the whole of it.mp4", "Already small: it's HEVC."],
].map(([name, reason]) =>
  video({
    path: `D:\\Videos\\Holidays\\${name}`,
    name: name as string,
    bytes: 3.4 * GB,
    state: "left",
    reason: reason as string,
    ticked: false,
  }),
);

/** What's in each folder, by the address the tree asks at. */
export const TREES: Record<string, Tree> = {
  "D:\\Videos": { path: "D:\\Videos", children: [CONCERTS, HOLIDAYS] },
  "D:\\Videos\\Concerts": { path: "D:\\Videos\\Concerts", children: [CONCERT, SMALL] },
};

export const PLAN: Plan = {
  videos: 312,
  reading: 0,
  inJobs: 0,
  bytes: 2.41 * TB,
  after: 0.92 * TB,
  saves: 1.49 * TB,
  savesPercent: 62,
  work: 29.2 * 3600,
  measured: 24,
  measuring: false,
  guess: false,
  encoder: { name: "hevc_nvenc", label: "NVIDIA GeForce GTX 1660 Super", place: "card" },
  drives: [
    {
      drive: "D:",
      size: 4.0 * TB,
      free: 210 * GB,
      comesBack: 1.4 * TB,
      needs: 38 * GB,
      fits: true,
    },
    { drive: "F:", size: 2.0 * TB, free: 1.1 * TB, comesBack: 0.1 * TB, needs: 6 * GB, fits: true },
  ],
  away: [],
  finishTonight: at(25, 4, 12),
  finishNow: at(22, 19, 7),
  giveOrTake: 20 * 60,
  fits: true,
  problem: null,
  languages: [
    { code: "eng", name: "English", videos: 296 },
    { code: "jpn", name: "Japanese", videos: 41 },
    { code: "spa", name: "Spanish", videos: 38 },
    { code: "fra", name: "French", videos: 12 },
    { code: null, name: "No language", videos: 24 },
  ],
};

/** The plan while the first samples are still being tried: nothing measured yet. */
export const MEASURING: Plan = {
  ...PLAN,
  after: null,
  saves: null,
  savesPercent: null,
  work: null,
  measured: 0,
  measuring: true,
  finishTonight: null,
  finishNow: null,
  giveOrTake: null,
};

/** The plan when D: hasn't the room a job needs on it. */
export const NOT_FITTING: Plan = {
  ...PLAN,
  drives: [
    {
      drive: "D:",
      size: 4.0 * TB,
      free: 12 * GB,
      comesBack: 1.4 * TB,
      needs: 38 * GB,
      fits: false,
    },
    { drive: "F:", size: 2.0 * TB, free: 1.1 * TB, comesBack: 0.1 * TB, needs: 6 * GB, fits: true },
  ],
  fits: false,
  problem:
    "D: needs 38 GB free to work in, and has 12 GB. Make room there, or save to a new folder.",
};

/** The plan while F: isn't connected: nothing's known of the room on it. */
export const DRIVE_AWAY: Plan = {
  ...PLAN,
  drives: [
    ...PLAN.drives.slice(0, 1),
    { drive: "F:", size: 0, free: 0, comesBack: 0.1 * TB, needs: 6 * GB, fits: false },
  ],
  away: ["F:\\Phone"],
  fits: false,
  problem: "F: isn't connected. Connect it, or untick its videos.",
};

/** Lengths for so many blocks, adding up to `total` minutes: the boards' own spread. */
function lengths(count: number, total: number, seed: number): number[] {
  let s = seed;
  const weights: number[] = [];
  for (let i = 0; i < count; i++) {
    s = (s * 1103515245 + 12345) % 2147483648;
    weights.push(0.4 + (s / 2147483648) * 1.6 + (i % 11 === 3 ? 2.4 : 0));
  }
  const sum = weights.reduce((a, b) => a + b, 0);
  return weights.map((weight) => (weight / sum) * total);
}

/** Blocks of one kind from `from` minutes into the night, `count` of them over `total` minutes. */
function blocks(
  kind: "done" | "planned",
  from: number,
  count: number,
  total: number,
  seed: number,
) {
  let start = from;
  return lengths(count, total, seed).map((length, place) => {
    const block = {
      start: start * 60,
      length: length * 60,
      kind,
      done: null,
      fileId: kind === "done" ? 1000 + seed * 100 + place : null,
    };
    start += length;
    return block;
  });
}

export const NIGHTS: Night[] = [
  {
    date: "2026-12-21",
    label: "Mon night",
    note: "96 videos done",
    now: false,
    blocks: blocks("done", 0, 96, 480, 7),
  },
  {
    date: "2026-12-22",
    label: "Tue night",
    note: "01:34 · 32 done",
    now: true,
    blocks: [
      ...blocks("done", 0, 32, 143, 19),
      { start: 143 * 60, length: 18 * 60, kind: "now", done: 0.61, fileId: 129 },
      ...blocks("planned", 161, 56, 319, 23),
    ],
  },
  {
    date: "2026-12-23",
    label: "Wed night",
    note: "84 planned",
    now: false,
    blocks: blocks("planned", 0, 84, 480, 31),
  },
  {
    date: "2026-12-24",
    label: "Thu night",
    note: "ends Fri 04:10",
    now: false,
    blocks: blocks("planned", 0, 43, 310, 43),
  },
];

export const NOW: JobNow = {
  id: 7,
  title: "D:\\Videos, F:\\Phone",
  to: "replace",
  originals: "delete",
  folder: null,
  when: "tonight",
  state: "running",
  videos: 312,
  reading: 0,
  done: 128,
  leftAlone: 0,
  failed: 0,
  bytesBefore: 2.41 * TB,
  bytesAfter: 0.92 * TB,
  work: 29.2 * 3600,
  workLeft: 18 * 3600 + 36 * 60,
  finish: at(25, 4, 12),
  giveOrTake: 20 * 60,
  createdAt: at(21, 14, 12),
  startedAt: at(21, 23, 0),
  endedAt: null,
  endedEarly: false,
  endsAfter: null,
  progress: 0.364,
  guess: false,
  why: null,
  lastNight: { said: 8 * 3600, took: 7 * 3600 + 52 * 60 },
  waitingFor: null,
  file: {
    id: 129,
    path: "D:\\Videos\\Concerts\\Concert 2018.mkv",
    name: "Concert 2018.mkv",
    bytes: 38.2 * GB,
    after: 13.6 * GB,
    step: "shrinking",
    steps: [
      { step: "measuring", state: "done", seconds: 120 },
      { step: "shrinking", state: "now", seconds: 1020 },
      { step: "checking", state: "next", seconds: 60 },
      { step: "swapping", state: "next", seconds: 5 },
    ],
    progress: 0.61,
    speed: 9.1,
    piece: 31,
    pieces: 52,
    left: 7 * 60,
  },
  nights: NIGHTS,
};

/** The same job, paused by the owner. */
export const PAUSED: JobNow = {
  ...NOW,
  state: "paused",
  nights: NIGHTS,
};

/** The same job, asked to end after the video it's on: that video's work is all it has left. */
export const ENDING: JobNow = {
  ...NOW,
  endsAfter: "Concert 2018.mkv",
  workLeft: 7 * 60,
  finish: at(23, 1, 41),
  giveOrTake: 60,
  nights: [
    NIGHTS[0],
    { ...NIGHTS[1], note: "ends 01:41", blocks: NIGHTS[1]?.blocks.slice(0, 33) },
  ] as Night[],
};

/** A job started on Monday afternoon for tonight: waiting for its night. */
export const WAITING: JobNow = {
  ...NOW,
  state: "waiting",
  done: 0,
  progress: 0,
  workLeft: 29.2 * 3600,
  startedAt: null,
  lastNight: null,
  waitingFor: "the night (23:00)",
  file: null,
  nights: [
    { ...NIGHTS[0], note: "96 planned", now: false, blocks: blocks("planned", 0, 96, 480, 7) },
    {
      ...NIGHTS[1],
      note: "89 planned",
      now: false,
      blocks: blocks("planned", 0, 89, 480, 19),
    },
    NIGHTS[2],
    NIGHTS[3],
  ] as Night[],
};

function summary(change: Partial<JobSummary> & Pick<JobSummary, "id" | "title">): JobSummary {
  return {
    to: "replace",
    originals: "keep",
    folder: null,
    when: "now",
    state: "done",
    videos: 0,
    reading: 0,
    done: 0,
    leftAlone: 0,
    failed: 0,
    bytesBefore: 0,
    bytesAfter: null,
    work: 0,
    workLeft: 0,
    finish: null,
    giveOrTake: null,
    createdAt: at(18, 10, 0),
    startedAt: at(18, 10, 1),
    endedAt: at(18, 20, 0),
    endedEarly: false,
    endsAfter: null,
    ...change,
  };
}

export const TAPES = summary({
  id: 8,
  title: "H:\\Old tapes",
  to: "folder",
  folder: "E:\\Smaller",
  when: "now",
  state: "waiting",
  videos: 48,
  bytesBefore: 410 * GB,
  bytesAfter: 150 * GB,
  work: 9 * 3600,
  workLeft: 9 * 3600,
  finish: at(26, 5, 8),
  giveOrTake: 25 * 60,
  createdAt: at(22, 9, 30),
  startedAt: null,
  endedAt: null,
});

export const RECORDINGS = summary({
  id: 6,
  title: "G:\\Recordings",
  videos: 64,
  done: 62,
  leftAlone: 2,
  bytesBefore: 210 * GB,
  bytesAfter: 74 * GB,
  work: 6 * 3600,
  createdAt: at(19, 21, 0),
  startedAt: at(19, 23, 0),
  endedAt: at(20, 5, 2),
});

export const CAMERA = summary({
  id: 5,
  title: "F:\\Camera",
  to: "folder",
  folder: "E:\\Smaller",
  videos: 40,
  done: 40,
  bytesBefore: 96 * GB,
  bytesAfter: 31 * GB,
  work: 2 * 3600,
  createdAt: at(19, 9, 0),
  startedAt: at(19, 9, 1),
  endedAt: at(19, 11, 3),
});

/** Waiting after the tapes, its videos replaced and kept 7 days. */
export const CONCERTS_JOB = summary({
  id: 10,
  title: "G:\\Concerts",
  when: "now",
  state: "waiting",
  videos: 22,
  bytesBefore: 180 * GB,
  bytesAfter: 64 * GB,
  work: 6 * 3600,
  workLeft: 6 * 3600,
  finish: at(26, 11, 8),
  giveOrTake: 20 * 60,
  createdAt: at(22, 10, 0),
  startedAt: null,
  endedAt: null,
});

/** Waiting last, its originals deleted once checked. */
export const FAMILY_JOB = summary({
  id: 11,
  title: "E:\\Family",
  originals: "delete",
  when: "now",
  state: "waiting",
  videos: 96,
  bytesBefore: 120 * GB,
  bytesAfter: 41 * GB,
  work: 14 * 3600,
  workLeft: 14 * 3600,
  finish: at(27, 1, 8),
  giveOrTake: 30 * 60,
  createdAt: at(22, 11, 0),
  startedAt: null,
  endedAt: null,
});

/** Ended after the video it was on, as asked, with most of its videos not started. */
export const TRIPS_JOB = summary({
  id: 3,
  title: "F:\\Trips",
  state: "cancelled",
  endedEarly: true,
  videos: 20,
  done: 3,
  bytesBefore: 64 * GB,
  bytesAfter: 51 * GB,
  work: 5 * 3600,
  createdAt: at(17, 20, 0),
  startedAt: at(17, 20, 1),
  endedAt: at(17, 20, 52),
});

/** Cancelled before any of its videos was done. */
export const SERIES_JOB = summary({
  id: 4,
  title: "E:\\Series",
  state: "cancelled",
  videos: 680,
  bytesBefore: 453 * GB,
  bytesAfter: 453 * GB,
  work: 120 * 3600,
  createdAt: at(18, 9, 0),
  startedAt: at(18, 9, 1),
  endedAt: at(18, 9, 20),
});

export const JOBS: Jobs = {
  savedSoFar: 741 * GB,
  now: NOW,
  next: [TAPES, CONCERTS_JOB, FAMILY_JOB],
  done: [
    { day: "2026-12-20", jobs: [RECORDINGS] },
    { day: "2026-12-19", jobs: [CAMERA] },
    { day: "2026-12-18", jobs: [SERIES_JOB] },
  ],
  swappedFrom: null,
};

export const NOTHING_RUNNING: Jobs = { ...JOBS, now: null, next: [] };

export const RECORDINGS_VIDEOS: JobDetail = {
  ...RECORDINGS,
  files: [
    {
      id: 41,
      path: "G:\\Recordings\\Concert 2015.mkv",
      name: "Concert 2015.mkv",
      state: "done",
      reason: null,
      bytesBefore: 24.6 * GB,
      bytesAfter: 8.7 * GB,
      quality: 96.2,
      worst: 93.1,
      estimate: 27 * 60,
      took: 25 * 60,
    },
    {
      id: 42,
      path: "G:\\Recordings\\Concert 2016.mkv",
      name: "Concert 2016.mkv",
      state: "done",
      reason: null,
      bytesBefore: 19.8 * GB,
      bytesAfter: 7.1 * GB,
      quality: 95.8,
      worst: 93.4,
      estimate: 22 * 60,
      took: 23 * 60,
    },
    {
      id: 43,
      path: "G:\\Recordings\\Interview.mp4",
      name: "Interview.mp4",
      state: "left",
      reason: "Already small: it's HEVC",
      bytesBefore: 2.4 * GB,
      bytesAfter: null,
      quality: null,
      worst: null,
      estimate: null,
      took: null,
    },
    {
      id: 44,
      path: "G:\\Recordings\\Rehearsal.mkv",
      name: "Rehearsal.mkv",
      state: "left",
      reason: "It would save less than 10%, so it's left as it is.",
      bytesBefore: 3.2 * GB,
      bytesAfter: null,
      quality: null,
      worst: null,
      estimate: null,
      took: null,
    },
    {
      id: 45,
      path: "G:\\Recordings\\Soundcheck.mkv",
      name: "Soundcheck.mkv",
      state: "done",
      reason: null,
      bytesBefore: 11.2 * GB,
      bytesAfter: 3.9 * GB,
      quality: 96.6,
      worst: 94.0,
      estimate: 13 * 60,
      took: 12 * 60,
    },
  ],
};

export const CARD: FileCard = {
  id: 41,
  jobId: 6,
  path: "G:\\Recordings\\Concert 2015.mkv",
  name: "Concert 2015.mkv",
  folder: "G:\\Recordings",
  shrunkAt: at(20, 2, 14),
  before: { codec: "H.264", bytes: 24.6 * GB },
  after: { codec: "HEVC", bytes: 8.7 * GB },
  quality: 96.2,
  worst: 93.1,
  target: "same",
  saved: 15.9 * GB,
  savedPercent: 65,
  duration: 2 * 3600 + 41 * 60,
  tracks: { sound: 4, subtitles: 2, chapters: true, attachments: 0 },
  leftOut: null,
  checks: { length: true, tracks: true, playsToEnd: true, nameAndDates: true },
  layers: null,
  moment: 4360,
  canCompare: true,
  keptUntil: "2026-12-27",
  canPutBack: true,
  keptAway: false,
};

/** A made-up frame: a stage under lights, as the boards draw one. The same scene before and after,
 * as a copy that looks the same should be. */
export const STAGE = `<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="480" viewBox="0 0 880 330" preserveAspectRatio="xMidYMid slice">
<defs>
<linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#120a22"/><stop offset="1" stop-color="#05040a"/></linearGradient>
<linearGradient id="beamA" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ff5fd6" stop-opacity=".75"/><stop offset="1" stop-color="#ff5fd6" stop-opacity="0"/></linearGradient>
<linearGradient id="beamB" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#6f9bff" stop-opacity=".8"/><stop offset="1" stop-color="#6f9bff" stop-opacity="0"/></linearGradient>
<radialGradient id="haze" cx=".5" cy=".55" r=".5"><stop offset="0" stop-color="#ffffff" stop-opacity=".16"/><stop offset="1" stop-color="#ffffff" stop-opacity="0"/></radialGradient>
</defs>
<rect width="880" height="330" fill="url(#sky)"/>
<polygon points="190,0 230,0 380,250 250,250" fill="url(#beamA)"/>
<polygon points="430,0 452,0 520,250 360,250" fill="url(#beamB)"/>
<polygon points="650,0 690,0 640,250 500,250" fill="url(#beamA)"/>
<ellipse cx="440" cy="190" rx="360" ry="90" fill="url(#haze)"/>
<rect x="0" y="236" width="880" height="16" fill="#1d1630"/>
<rect x="0" y="236" width="880" height="2" fill="#5b4a86"/>
<g fill="#050409">
<circle cx="330" cy="162" r="12"/><rect x="316" y="176" width="28" height="62" rx="10"/>
<circle cx="452" cy="150" r="13"/><rect x="437" y="165" width="30" height="73" rx="11"/>
<rect x="424" y="196" width="58" height="7" rx="3.5" transform="rotate(-18 453 199)"/>
<circle cx="572" cy="164" r="12"/><rect x="558" y="178" width="28" height="60" rx="10"/>
</g>
<g fill="#020203">
<circle cx="30" cy="300" r="26"/><circle cx="88" cy="292" r="24"/><circle cx="146" cy="304" r="27"/><circle cx="206" cy="294" r="25"/><circle cx="268" cy="302" r="26"/><circle cx="330" cy="290" r="24"/><circle cx="392" cy="300" r="27"/><circle cx="454" cy="292" r="25"/><circle cx="516" cy="303" r="26"/><circle cx="578" cy="291" r="24"/><circle cx="640" cy="301" r="27"/><circle cx="702" cy="293" r="25"/><circle cx="764" cy="302" r="26"/><circle cx="826" cy="292" r="24"/><circle cx="880" cy="300" r="26"/>
<rect x="0" y="306" width="880" height="24"/>
<rect x="200" y="238" width="12" height="46" rx="6" transform="rotate(-12 206 284)"/><rect x="640" y="236" width="12" height="48" rx="6" transform="rotate(10 646 284)"/>
</g>
</svg>`;
