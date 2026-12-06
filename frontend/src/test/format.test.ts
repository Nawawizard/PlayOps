import { describe, expect, it } from "vitest";
import { fmtNum, fromLocalInput, label, toLocalInput, today } from "@/lib/format";
import { qs } from "@/lib/api";

describe("format helpers", () => {
  it("formats numbers with Indonesian separators", () => {
    expect(fmtNum(1234.5)).toBe("1.234,5");
    expect(fmtNum(null)).toBe("—");
  });
  it("round-trips datetime-local values", () => {
    const iso = fromLocalInput("2026-03-01T08:30")!;
    expect(toLocalInput(iso)).toBe("2026-03-01T08:30");
    expect(fromLocalInput("")).toBeNull();
  });
  it("today() is the local calendar date", () => {
    const d = new Date();
    expect(today()).toBe(`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`);
  });
  it("translates known codes and falls back to the raw value", () => {
    expect(label("event", "ongoing")).toBe("Berlangsung");
    expect(label("event", "custom_x")).toBe("custom_x");
    expect(label("event", null)).toBe("—");
  });
});

describe("query string builder", () => {
  it("drops empty values and encodes the rest", () => {
    const s = qs({ a: "x y", b: "", c: null, d: false, e: 0, f: undefined });
    expect(s).toContain("a=x+y");
    expect(s).not.toContain("b=");
    expect(s).not.toContain("c=");
    expect(s).toContain("e=0");
  });
});
