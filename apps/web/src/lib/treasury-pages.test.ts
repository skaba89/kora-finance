import { describe, expect, it } from "vitest";

import { pageOffset, TREASURY_PAGE_SIZE, treasuryHref, treasuryView } from "./treasury-pages";

describe("pagination de la trésorerie", () => {
  it("page de 200 : le plafond de l'API", () => {
    expect(TREASURY_PAGE_SIZE).toBe(200);
    expect(pageOffset(1)).toBe(0);
    expect(pageOffset(3)).toBe(400);
  });

  it("lit la vue de l'URL, pages à 1 par défaut", () => {
    expect(treasuryView({})).toEqual({ mouvements: 1, releves: 1, lignes: 1 });
    expect(treasuryView({ compte: "b1", releve: ["r1", "r2"], ligne: "l1", mouvements: "2", lignes: "4" })).toEqual({
      compte: "b1",
      releve: "r1",
      ligne: "l1",
      mouvements: 2,
      releves: 1,
      lignes: 4,
    });
  });

  it.each(["0", "-1", "2.5", "1e3", "abc", "", "99999999999999999"])("page invalide %j ramenée à 1", (value) => {
    expect(treasuryView({ mouvements: value }).mouvements).toBe(1);
  });

  it("lien : conserve la vue, omet la première page et les champs vides", () => {
    const view = treasuryView({ compte: "b1", releve: "r1", lignes: "2", mouvements: "3" });
    expect(treasuryHref(view, {})).toBe("?compte=b1&releve=r1&mouvements=3&lignes=2");
    expect(treasuryHref(view, { ligne: "l9" })).toBe("?compte=b1&releve=r1&ligne=l9&mouvements=3&lignes=2");
    expect(treasuryHref(view, { lignes: 1, ligne: undefined })).toBe("?compte=b1&releve=r1&mouvements=3");
    expect(treasuryHref(view, { releve: undefined, lignes: 1 })).toBe("?compte=b1&mouvements=3");
  });
});
