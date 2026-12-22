import { describe, expect, it } from "vitest";
import { readTime } from "./time-field";

describe("readTime", () => {
  it("reads a time however it's typed, as the 24-hour clock", () => {
    expect(readTime("23:00")).toBe("23:00");
    expect(readTime("23")).toBe("23:00");
    expect(readTime("2300")).toBe("23:00");
    expect(readTime("23.00")).toBe("23:00");
    expect(readTime(" 7:30 ")).toBe("07:30");
    expect(readTime("730")).toBe("07:30");
    expect(readTime("7")).toBe("07:00");
    expect(readTime("24:00")).toBe("00:00");
  });

  it("isn't fooled by what isn't a time", () => {
    for (const typed of ["", "25:00", "23:60", "24:30", "half six", "7pm", "12345"]) {
      expect(readTime(typed)).toBeNull();
    }
  });
});
