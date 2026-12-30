import { describe, expect, it } from "vitest";
import {
  about,
  bytes,
  bytesLike,
  dayAt,
  dayHeading,
  dayName,
  finishAbout,
  fullDay,
  giveOrTake,
  hoursAndMinutes,
  moment,
  nightAfter,
  onDay,
  span,
  videoBytes,
} from "./figures";

/** Tuesday 22 December 2026, 14:10, where the PC is. */
const NOW = new Date(2026, 11, 22, 14, 10);

/** A moment where the PC is, as the engine sends it (ISO-8601). */
const at = (day: number, hour: number, minute: number) =>
  new Date(2026, 11, day, hour, minute).toISOString();

describe("sizes", () => {
  it("writes many videos and drives as the boards do", () => {
    expect(bytes(2.41e12)).toBe("2.4 TB");
    expect(bytes(210e9)).toBe("210 GB");
    expect(bytes(38e9)).toBe("38 GB");
    expect(bytes(6.02e9)).toBe("6 GB"); // its nought dropped
    expect(bytes(4.0008e12)).toBe("4 TB");
    expect(bytes(650e6)).toBe("650 MB");
    expect(bytes(0)).toBe("0 KB");
  });

  it("moves up a unit when rounding reaches a thousand of the one below", () => {
    expect(bytes(999.6e9)).toBe("1 TB"); // never "1000 GB"
    expect(bytes(999.4e9)).toBe("999 GB");
    expect(bytes(999.6e6)).toBe("1 GB");
    expect(bytes(999.6e3)).toBe("1 MB");
    expect(videoBytes(999.6e9)).toBe("1 TB");
    expect(videoBytes(999.96e6)).toBe("1 GB");
  });

  it("keeps a video's decimal under 100 GB", () => {
    expect(videoBytes(38.2e9)).toBe("38.2 GB");
    expect(videoBytes(8.7e9)).toBe("8.7 GB");
    expect(videoBytes(128.4e9)).toBe("128 GB");
  });

  it("writes a size in the unit of the one beside it when that's terabytes", () => {
    expect(bytesLike(0.92e12, 2.41e12)).toBe("0.9 TB");
    expect(bytesLike(0.1e12, 2e12)).toBe("0.1 TB");
    expect(bytesLike(74e9, 210e9)).toBe("74 GB");
  });

  it("never says nought terabytes: what's too small for one decimal keeps its own unit", () => {
    expect(bytesLike(130e6, 1.02e12)).toBe("130 MB");
    expect(bytesLike(42e9, 4e12)).toBe("42 GB");
    expect(bytesLike(0.06e12, 2e12)).toBe("0.1 TB"); // still rounds to a tenth
  });
});

describe("lengths of time", () => {
  it("says how long, to the minute", () => {
    expect(span(18 * 3600 + 36 * 60)).toBe("18 h 36 min");
    expect(span(7 * 60 + 10)).toBe("7 min");
    expect(span(2 * 3600 + 41 * 60)).toBe("2 h 41 min");
    expect(span(3 * 3600)).toBe("3 h");
    expect(span(40)).toBe("40 s");
  });

  it("says work as near as it's worth saying", () => {
    expect(about(29.2 * 3600)).toBe("29 h");
    expect(about(9 * 3600 + 120)).toBe("9 h");
    expect(about(100 * 60)).toBe("1 h 40 min");
    expect(about(41 * 60)).toBe("40 min");
    expect(about(59 * 60)).toBe("1 h");
    expect(about(30)).toBe("a minute");
  });

  it("puts what was said beside what it took as a clock would", () => {
    expect(hoursAndMinutes(8 * 3600)).toBe("8 h 00");
    expect(hoursAndMinutes(7 * 3600 + 52 * 60)).toBe("7 h 52");
    expect(hoursAndMinutes(52 * 60)).toBe("52 min");
  });

  it("rounds how sure a finish is to 5, 10, 20 or 30 minutes, then half hours", () => {
    expect(giveOrTake(4 * 60)).toBe("5 min");
    expect(giveOrTake(12 * 60)).toBe("10 min");
    expect(giveOrTake(19 * 60)).toBe("20 min");
    expect(giveOrTake(40 * 60)).toBe("30 min");
    expect(giveOrTake(70 * 60)).toBe("1 h");
    expect(giveOrTake(100 * 60)).toBe("1 h 30 min");
  });

  it("writes a moment in a video", () => {
    expect(moment(4360)).toBe("1:12:40");
    expect(moment(245.6)).toBe("4:05");
  });
});

describe("days and the clock", () => {
  it("names a day within a week either way, else its date", () => {
    expect(dayName(new Date(2026, 11, 22, 23, 0), NOW)).toBe("today");
    expect(dayName(new Date(2026, 11, 25, 4, 10), NOW)).toBe("Friday");
    expect(dayName(new Date(2026, 11, 25, 4, 10), NOW, "short")).toBe("Fri");
    expect(dayName(new Date(2026, 11, 20), NOW)).toBe("Sunday");
    expect(dayName(new Date(2027, 0, 2), NOW)).toBe("2 January");
  });

  it("says a finish about, rounded as near as it's sure", () => {
    expect(finishAbout(at(25, 4, 12), 20 * 60, NOW)).toBe("Friday about 04:10");
    expect(finishAbout(at(22, 19, 7), 20 * 60, NOW, "short")).toBe("today about 19:10");
    expect(finishAbout(at(23, 19, 7), 5 * 60, NOW, "short")).toBe("Wed about 19:05");
    expect(finishAbout(at(23, 4, 50), 2 * 3600, NOW)).toBe("Wednesday about 05:00");
    expect(finishAbout(at(26, 5, 8), null, NOW, "short")).toBe("Sat about 05:10");
  });

  it("says when the night starts for a job that waits for it", () => {
    const night = (day: number, hour: number, minute: number) =>
      nightAfter(new Date(2026, 11, day, hour, minute), "23:00", "07:00");
    expect(night(22, 15, 0)).toEqual(new Date(2026, 11, 22, 23, 0)); // by day: tonight
    expect(night(23, 7, 0)).toEqual(new Date(2026, 11, 23, 23, 0)); // as the night ends
    expect(night(22, 23, 30)).toBeNull(); // at night already: it carries straight on
    expect(night(23, 4, 10)).toBeNull();
    expect(nightAfter(new Date(2026, 11, 22, 15, 0), "01:00", "06:00")).toEqual(
      new Date(2026, 11, 23, 1, 0),
    );
    expect(nightAfter(new Date(2026, 11, 22, 15, 0), "09:00", "09:00")).toBeNull(); // all day
    expect(dayAt(new Date(2026, 11, 23, 23, 0).toISOString(), NOW, "short")).toBe("Wed at 23:00");
  });

  it("says when something happened", () => {
    expect(dayAt(at(21, 23, 0), NOW)).toBe("Monday at 23:00");
    expect(dayAt(at(22, 9, 5), NOW)).toBe("today at 09:05");
    expect(onDay(at(20, 3, 0), NOW)).toBe("on Sunday");
    expect(onDay(at(22, 3, 0), NOW)).toBe("today");
  });

  it("heads a day's list, and writes a day in full", () => {
    expect(dayHeading("2026-12-22", NOW)).toBe("Today");
    expect(dayHeading("2026-12-20", NOW)).toBe("Sunday");
    expect(dayHeading("2026-12-01", NOW)).toBe("1 December");
    expect(fullDay("2026-12-27")).toBe("Sunday 27 December");
    expect(fullDay(at(27, 3, 0))).toBe("Sunday 27 December");
  });
});
