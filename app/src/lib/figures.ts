/**
 * How Tatami writes the figures of shrinking, on Shrink and Jobs: sizes, lengths of time, days and
 * times on the clock. Numbers stay human ("about 29 h", "Done Friday about 04:10"), and a day is
 * its name within a week either way ("Sunday"), else its date. `now` is the moment they're read
 * from (the clock, unless a test says).
 */

const TB = 1e12;
const GB = 1e9;
const MB = 1e6;
const KB = 1e3;

/** "2.4" from 2.4, "6" from 6.0: a figure with one decimal, its last nought dropped. */
function decimal(value: number): string {
  return value.toFixed(1).replace(/\.0$/, "");
}

/**
 * A size of many videos or a drive: "2.4 TB", "210 GB", "6 GB", "4 TB", "650 MB". One that rounds
 * to a thousand of its unit is written in the next: "1 TB", never "1000 GB".
 */
export function bytes(n: number): string {
  if (n >= TB) return `${decimal(n / TB)} TB`;
  if (n >= 10 * GB) return whole(n, GB, "GB");
  if (n >= GB) return `${decimal(n / GB)} GB`;
  if (n >= MB) return whole(n, MB, "MB");
  return n > 0 ? whole(Math.max(n, KB), KB, "KB") : "0 KB";
}

/** A size in whole units, or in the unit above once it rounds to a thousand of them. */
function whole(n: number, unit: number, name: string): string {
  const rounded = Math.round(n / unit);
  return rounded >= 1000 ? bytes(rounded * unit) : `${rounded} ${name}`;
}

/** A video's size, a decimal kept under 100 GB: "38.2 GB", "8.7 GB", "128 GB", "650 MB". */
export function videoBytes(n: number): string {
  if (n >= TB) return `${decimal(n / TB)} TB`;
  if (n >= 100 * GB) return whole(n, GB, "GB");
  if (n >= GB) return `${decimal(n / GB)} GB`;
  return bytes(n);
}

/** A size beside another, in its unit when that's terabytes: "0.9 TB" beside "2.4 TB". */
export function bytesLike(n: number, like: number): string {
  // Under a twentieth of a terabyte, one decimal would say nought: that keeps its own unit.
  return like >= TB && n >= 0.05 * TB ? `${decimal(n / TB)} TB` : bytes(n);
}

/** How long something takes, to the minute: "18 h 36 min", "7 min", "2 h 41 min", "40 s". */
export function span(seconds: number): string {
  if (seconds < 59.5) return `${Math.max(1, Math.round(seconds))} s`;
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes} min`;
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  return rest ? `${hours} h ${rest} min` : `${hours} h`;
}

/** Work still to do, as near as it's worth saying: "29 h", "1 h 40 min", "40 min", "a minute". */
export function about(seconds: number): string {
  if (seconds < 90) return "a minute";
  const fives = Math.max(5, Math.round(seconds / 300) * 5);
  if (fives < 60) return `${fives} min`;
  if (seconds < 10 * 3600) return span(Math.round(seconds / 600) * 600);
  return `${Math.round(seconds / 3600)} h`;
}

/** What was said beside what it took, as a clock would: "8 h 00", "7 h 52", "52 min". */
export function hoursAndMinutes(seconds: number): string {
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes} min`;
  return `${Math.floor(minutes / 60)} h ${String(minutes % 60).padStart(2, "0")}`;
}

/** How sure a finish is, rounded to 5, 10, 20 or 30 minutes, then half hours: "20 min", "1 h". */
export function giveOrTake(seconds: number): string {
  const minutes = seconds / 60;
  if (minutes <= 7.5) return "5 min";
  if (minutes <= 15) return "10 min";
  if (minutes <= 25) return "20 min";
  if (minutes <= 45) return "30 min";
  return span(Math.round(minutes / 30) * 1800);
}

/** A moment in a video: "1:12:40", "4:05". */
export function moment(seconds: number): string {
  const whole = Math.max(0, Math.floor(seconds));
  const hours = Math.floor(whole / 3600);
  const minutes = Math.floor((whole % 3600) / 60);
  const rest = String(whole % 60).padStart(2, "0");
  return hours ? `${hours}:${String(minutes).padStart(2, "0")}:${rest}` : `${minutes}:${rest}`;
}

/** A time on the clock: "04:10". */
export function clock(at: Date): string {
  return at.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
}

/** A day of the calendar, read where the PC is: "2026-12-20" as that day, a full time as its day. */
function dayOf(when: string): Date {
  const plain = /^(\d{4})-(\d{2})-(\d{2})$/.exec(when);
  if (plain) return new Date(Number(plain[1]), Number(plain[2]) - 1, Number(plain[3]));
  const at = new Date(when);
  return new Date(at.getFullYear(), at.getMonth(), at.getDate());
}

/** Days from `now`'s day to `at`'s: 0 today, 1 tomorrow, -1 yesterday. */
function daysAway(at: Date, now: Date): number {
  const day = new Date(at.getFullYear(), at.getMonth(), at.getDate());
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  return Math.round((day.getTime() - today.getTime()) / 86_400_000);
}

/**
 * A day as the owner reads it: "today", its name within six days either way ("Friday", or "Fri"
 * short), else its date ("2 January", or "2 Jan" short).
 */
export function dayName(at: Date, now: Date, form: "long" | "short" = "long"): string {
  const away = daysAway(at, now);
  if (away === 0) return "today";
  if (Math.abs(away) <= 6) return at.toLocaleDateString("en-GB", { weekday: form });
  return at.toLocaleDateString("en-GB", { day: "numeric", month: form });
}

/** A day's name with a capital, as a list's heading: "Today", "Sunday", "13 December". */
export function dayHeading(day: string, now: Date): string {
  const name = dayName(dayOf(day), now);
  return name.charAt(0).toUpperCase() + name.slice(1);
}

/** A day in full: "Sunday 27 December". */
export function fullDay(day: string): string {
  return dayOf(day).toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" });
}

/**
 * When something will be done, about, in its two parts: the day ("Friday", "today", or "Fri"
 * short) and the time, rounded as near as how sure it is: to 5 minutes, 10, or 30 from an hour's
 * give or take.
 */
export function finishParts(
  finish: string,
  sure: number | null,
  now: Date,
  form: "long" | "short" = "long",
): { day: string; time: string } {
  const step = sure !== null && sure >= 3600 ? 30 : sure !== null && sure < 1200 ? 5 : 10;
  const at = new Date(finish);
  at.setSeconds(0, 0);
  at.setMinutes(Math.round(at.getMinutes() / step) * step);
  return { day: dayName(at, now, form), time: clock(at) };
}

/** When something will be done, about: "Friday about 04:10", "today about 19:10". */
export function finishAbout(
  finish: string,
  sure: number | null,
  now: Date,
  form: "long" | "short" = "long",
): string {
  const { day, time } = finishParts(finish, sure, now, form);
  return `${day} about ${time}`;
}

/** When something started or happened: "Monday at 23:00", "today at 18:02" ("Mon" short). */
export function dayAt(when: string, now: Date, form: "long" | "short" = "long"): string {
  const at = new Date(when);
  return `${dayName(at, now, form)} at ${clock(at)}`;
}

/** Minutes past midnight of a time on the clock, as Settings keeps it: "23:00". */
function minutesOf(time: string): number {
  const [hours = 0, minutes = 0] = time.split(":").map(Number);
  return hours * 60 + minutes;
}

/**
 * When a job that runs nights only starts, once what's ahead of it is done at `finish`: as the
 * next night starts when that's by day; null when it's within the night's hours already (it
 * carries straight on). A night that starts as it ends is the whole day, as the engine has it.
 */
export function nightAfter(finish: Date, nightStart: string, nightEnd: string): Date | null {
  const start = minutesOf(nightStart);
  const end = minutesOf(nightEnd);
  const at = finish.getHours() * 60 + finish.getMinutes();
  const atNight = start < end ? at >= start && at < end : at >= start || at < end;
  if (start === end || atNight) return null;
  const night = new Date(finish);
  night.setHours(Math.floor(start / 60), start % 60, 0, 0);
  if (night < finish) night.setDate(night.getDate() + 1);
  return night;
}

/** The day something happened, in a sentence: "today", "on Sunday", "on 13 December". */
export function onDay(when: string, now: Date): string {
  const name = dayName(new Date(when), now);
  return name === "today" ? name : `on ${name}`;
}
