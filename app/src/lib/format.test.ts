import { describe, expect, it } from "vitest";
import { aboutTime, day, dayAndTime, madeAt, size, split } from "./format";

describe("aboutTime", () => {
  it("says how long in plain words, the time apart from its word", () => {
    expect(aboutTime(20)).toEqual({ word: "under", time: "1 min" });
    expect(aboutTime(90)).toEqual({ word: "about", time: "2 min" });
    expect(aboutTime(7 * 60 + 10)).toEqual({ word: "about", time: "7 min" });
    expect(aboutTime(59 * 60)).toEqual({ word: "about", time: "59 min" });
    expect(aboutTime(100 * 60)).toEqual({ word: "about", time: "1 h 40" });
    expect(aboutTime(65 * 60)).toEqual({ word: "about", time: "1 h 05" });
    expect(aboutTime(2 * 3600 + 10)).toEqual({ word: "about", time: "2 h" });
    expect(aboutTime(13.6 * 3600)).toEqual({ word: "about", time: "14 h" });
  });
});

describe("day", () => {
  it("says today and yesterday, and the date before that", () => {
    const now = new Date();
    const yesterday = new Date(now);
    yesterday.setDate(now.getDate() - 1);

    expect(day(now)).toBe("today");
    expect(day(yesterday)).toBe("yesterday");
    expect(day(new Date(2020, 9, 11, 3, 0))).toBe("11 October");
  });
});

describe("size", () => {
  it("writes sizes the way the boards do", () => {
    expect(size(0)).toBe("0 KB");
    expect(size(200)).toBe("1 KB");
    expect(size(320_400)).toBe("320 KB");
    expect(size(233_000_000)).toBe("233 MB");
    expect(size(1_100_000_000)).toBe("1.1 GB");
    expect(size(8_200_000_000)).toBe("8.2 GB");
    expect(size(16_400_000_000)).toBe("16 GB");
    expect(size(931_000_000_000)).toBe("931 GB");
    expect(size(1_240_000_000_000)).toBe("1.2 TB");
  });
});

describe("dayAndTime", () => {
  it("says today and yesterday, and the date before that", () => {
    const now = new Date();
    const today = new Date(now.getFullYear(), now.getMonth(), now.getDate(), 3, 0);
    const yesterday = new Date(today);
    yesterday.setDate(today.getDate() - 1);

    expect(dayAndTime(today)).toBe("today 03:00");
    expect(dayAndTime(yesterday)).toBe("yesterday 03:00");
    expect(dayAndTime(new Date(2020, 9, 11, 3, 0))).toBe("11 October 03:00");
  });
});

describe("madeAt", () => {
  it("says so when a backup's time can't be read", () => {
    expect(madeAt("not a time")).toBe("a backup Tatami no longer has");
  });
});

describe("split", () => {
  it("parts a path into its file name and its folder", () => {
    expect(split("D:\\Backups\\Tatami export.zip")).toEqual(["Tatami export.zip", "D:\\Backups"]);
  });
});
