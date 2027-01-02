import { describe, expect, it } from "vitest";

import { fr } from "@/lib/i18n/fr";

import { guidedChoices } from "./options";

const t = fr.guided;
const account = (id: string, number: string) => ({ id, number, label: `Compte ${number}` });
const options = {
  operations: [
    { code: "VENTE_COMPTANT", nature: "PRODUIT", treasury: true, party: null, target_treasury: false },
    { code: "FACTURE_FOURNISSEUR", nature: "CHARGE", treasury: false, party: "FOURNISSEUR", target_treasury: false },
    { code: "ENCAISSEMENT_CLIENT", nature: null, treasury: true, party: "CLIENT", target_treasury: false },
    { code: "VIREMENT_INTERNE", nature: null, treasury: true, party: null, target_treasury: true },
  ],
  natures: {
    PRODUIT: [{ account: account("n1", "701"), label: "Ventes de marchandises", label_en: "Sales of goods", vat_possible: true }],
    CHARGE: [],
  },
  treasury_accounts: [account("t1", "521"), account("t2", "571")],
  party_accounts: { CLIENT: [account("p1", "411")], FOURNISSEUR: [account("p2", "401")] },
  vat: { rate_basis_points: 1800, verified: false },
} as never;

describe("choix de la saisie guidée", () => {
  it("opération inconnue du dossier : aucun formulaire", () => {
    expect(guidedChoices({ ...(options as object), operations: [] } as never, "VENTE_COMPTANT", t, "fr")).toBeNull();
  });

  it("vente au comptant : natures de produit, trésorerie « reçu sur », TVA au format local", () => {
    const choices = guidedChoices(options, "VENTE_COMPTANT", t, "fr")!;
    expect(choices.natures).toEqual([{ id: "n1", label: "Ventes de marchandises (701)", vatPossible: true }]);
    expect(choices.treasury?.map((a) => a.id)).toEqual(["t1", "t2"]);
    expect([choices.parties, choices.target, choices.missing]).toEqual([null, null, null]);
    expect(choices.vat).toEqual({ ratePercent: "18", verified: false });
    expect(choices.labels).toMatchObject({ nature: t.natureIncome, treasury: t.receivedOn, party: null, reference: t.reference });
    expect(guidedChoices(options, "VENTE_COMPTANT", t, "en")!.natures?.[0]?.label).toBe("Sales of goods (701)");
  });

  it("facture fournisseur sans compte de charge : le manque est nommé", () => {
    const choices = guidedChoices(options, "FACTURE_FOURNISSEUR", t, "fr")!;
    expect(choices.missing).toBe(t.natureExpense);
    expect(choices.labels).toMatchObject({ party: t.supplier, reference: t.invoiceNumber, treasury: t.paidFrom });
  });

  it("encaissement client sans compte client ; virement interne avec compte d'arrivée", () => {
    const sansClient = guidedChoices({ ...(options as object), party_accounts: {} } as never, "ENCAISSEMENT_CLIENT", t, "fr")!;
    expect(sansClient.missing).toBe(t.client);
    const virement = guidedChoices({ ...(options as object), vat: null } as never, "VIREMENT_INTERNE", t, "fr")!;
    expect(virement.target).toEqual(virement.treasury);
    expect(virement.labels).toMatchObject({ treasury: t.from, target: t.to });
    expect(virement.vat).toBeNull();
  });

  it("aucun compte de trésorerie : le manque est nommé", () => {
    const choices = guidedChoices({ ...(options as object), treasury_accounts: [] } as never, "VENTE_COMPTANT", t, "fr")!;
    expect(choices.missing).toBe(t.paidFrom);
  });
});
