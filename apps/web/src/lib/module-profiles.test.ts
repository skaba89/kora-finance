import { describe, expect, it } from "vitest";
import type { components } from "@/lib/api/schema";
import { prepareProfilePayload, previewProfile, previewSelection } from "./module-profiles";

type Row = components["schemas"]["ModuleConfiguration"];
function row(module: Row["module"], released: boolean, dependencies: Row["dependencies"] = []): Row {
  return { module, released, dependencies, default_enabled: false, configured_enabled: null, configured_status: released ? "disabled" : "unreleased", revision: 0 };
}
describe("simulation des profils", () => {
  it("inclut les prérequis et exclut les modules indisponibles", () => {
    const result = previewProfile("commerce", [row("sales", true, ["accounting"]), row("accounting", true), row("payments", false)]);
    expect(result.selected).toEqual(["accounting", "sales"]);
    expect(result.unavailable).toContain("payments");
  });
  it("F20 : aucun profil prédéfini ne propose MakitiPlus, même s'il était publié", () => {
    const catalog = [row("sales", true), row("purchases", true), row("treasury", true), row("payments", true), row("makitiplus", true, ["sales"])];
    for (const profile of ["pme", "commerce", "cabinet"] as const) {
      const result = previewProfile(profile, catalog);
      expect(result.selected).not.toContain("makitiplus");
      expect(result.unavailable).not.toContain("makitiplus");
    }
  });
  it("refuse les dépendances manquantes et cycliques", () => {
    expect(previewProfile("complete", [row("forecast", true, ["treasury"])]).selected).toEqual([]);
    expect(previewProfile("complete", [row("sales", true, ["sales"])]).selected).toEqual([]);
  });
});

it("résout une sélection personnalisée sans activer les modules non livrés", () => {
  const catalog = [row("forecast", true, ["treasury"]), row("treasury", true), row("ocr", false)];
  expect(previewSelection(["forecast", "ocr"], catalog)).toEqual({ selected: ["forecast", "treasury"], unavailable: ["ocr"] });
  expect(previewSelection([], catalog).selected).toEqual([]);
});

it("prépare un instantané de toutes les révisions sans modifier le catalogue", () => {
  const catalog = [{ ...row("treasury", true), revision: 3 }, row("forecast", true, ["treasury"]), row("ocr", false)];
  expect(prepareProfilePayload(["forecast"], catalog)).toEqual({ selected: ["forecast", "treasury"], expected_revisions: { treasury: 3, forecast: 0, ocr: 0 } });
  expect(catalog[0]?.revision).toBe(3);
  expect(() => prepareProfilePayload(["ocr"], catalog)).toThrow();
  expect(() => prepareProfilePayload([], [...catalog, row("ocr", false)])).toThrow();
  expect(() => prepareProfilePayload([], [{ ...row("sales", true), revision: -1 }])).toThrow();
});
