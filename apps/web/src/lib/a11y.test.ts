import { describe, expect, it } from "vitest";

import { describedBy } from "./a11y";

describe("describedBy", () => {
  it("assemble les identifiants non vides", () => {
    expect(describedBy("a", undefined, "b", null, false, "c")).toBe("a b c");
  });

  it("retourne undefined sans identifiant utile", () => {
    expect(describedBy(undefined, null, false, "")).toBeUndefined();
  });
});
