import { describe, expect, it } from "vitest";
import type { components } from "@/lib/api/schema";
import { previewProfile, previewSelection } from "./module-profiles";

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
