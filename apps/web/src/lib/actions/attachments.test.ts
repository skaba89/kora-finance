import { afterEach, describe, expect, it, vi } from "vitest";

import { fr } from "@/lib/i18n/fr";
import { form, IDLE, nextHeadersMock, sentHeaders, stubApi } from "@/test/server-actions";

vi.mock("next/headers", () => nextHeadersMock());
vi.mock("next/cache", () => ({ refresh: vi.fn(), revalidatePath: vi.fn() }));

const attachments = await import("./attachments");
const C = "c1";
const base = `/api/v1/companies/${C}`;
const NATURE = "0b6c3f2e-8f4a-4c1e-9d2b-5a7e1c3d9f01";
const TREASURY = "0b6c3f2e-8f4a-4c1e-9d2b-5a7e1c3d9f02";
const PARTY = "0b6c3f2e-8f4a-4c1e-9d2b-5a7e1c3d9f03";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

function withFile(file?: File) {
  const data = new FormData();
  if (file) data.set("file", file);
  return data;
}

describe("pièces justificatives", () => {
  it("aucun fichier ou fichier vide : refus sans appel", async () => {
    const sent = stubApi();
    for (const data of [withFile(), withFile(new File([], "vide.pdf"))]) {
      expect(await attachments.uploadAttachmentAction(C, "e1", IDLE, data)).toEqual({
        status: "error",
        message: fr.attachments.noFile,
      });
    }
    expect(sent).toEqual([]);
  });

  it("envoi en corps brut avec le nom et le type du fichier ; 201 = pièce ajoutée", async () => {
    const sent = stubApi(() => ({ status: 201, body: {} }));
    const file = new File(["%PDF-1.7"], "facture 12.pdf", { type: "application/pdf" });
    expect(await attachments.uploadAttachmentAction(C, "e1", IDLE, withFile(file))).toEqual({
      status: "success",
      message: fr.attachments.added,
    });
    expect(sent[0]).toEqual({
      method: "POST",
      path: `${base}/entries/e1/attachments?filename=facture%2012.pdf`,
      body: "%PDF-1.7",
    });
    expect(sentHeaders[0]?.get("Content-Type")).toBe("application/pdf");
  });

  it("même fichier renvoyé (200) : signalé comme déjà joint ; type inconnu en octet-stream", async () => {
    stubApi(() => ({ status: 200, body: {} }));
    expect(await attachments.uploadAttachmentAction(C, "e1", IDLE, withFile(new File(["x"], "scan")))).toEqual({
      status: "success",
      message: fr.attachments.alreadyAttached,
    });
    expect(sentHeaders[0]?.get("Content-Type")).toBe("application/octet-stream");
  });

  it("type réel refusé par l'API : erreur rendue", async () => {
    stubApi(() => ({ status: 415, body: { detail: "Type de fichier non accepté.", code: "unsupported" } }));
    expect(await attachments.uploadAttachmentAction(C, "e1", IDLE, withFile(new File(["MZ"], "x.exe")))).toEqual({
      status: "error",
      message: "Type de fichier non accepté.",
      errors: [],
    });
  });

  it("retrait d'une pièce ; pièce d'une écriture validée refusée", async () => {
    const sent = stubApi(() => ({ status: 204 }));
    expect(await attachments.removeAttachmentAction(C, "p1", IDLE)).toEqual({ status: "success" });
    expect(sent[0]).toMatchObject({ method: "DELETE", path: `${base}/attachments/p1` });
    stubApi(() => ({ status: 409, body: { detail: "Pièce d'une écriture validée.", code: "conflict" } }));
    expect(await attachments.removeAttachmentAction(C, "p1", IDLE)).toMatchObject({ status: "error" });
  });
});

describe("lecture et proposition par l'IA (désactivées par défaut)", () => {
  it.each([
    ["lecture", attachments.requestAttachmentReadingAction, "reading", "Lecture demandée.", "Reading requested."],
    ["proposition", attachments.requestAiProposalAction, "ai-proposal", "Proposition demandée.", "Proposal requested."],
  ] as const)("%s : demande explicite, message dans la langue de la page", async (_, action, route, french, english) => {
    const sent = stubApi(() => ({ status: 202, body: {} }));
    expect(await action(C, "p1", false, IDLE)).toEqual({ status: "success", message: french });
    expect(await action(C, "p1", true, IDLE)).toEqual({ status: "success", message: english });
    expect(sent[0]).toMatchObject({ method: "POST", path: `${base}/attachments/p1/${route}` });
  });

  it.each([
    [attachments.requestAttachmentReadingAction, "La lecture documentaire est indisponible.", "Document reading is unavailable."],
    [attachments.requestAiProposalAction, "L'assistant IA est indisponible.", "The AI assistant is unavailable."],
  ] as const)("service coupé (503) : indisponibilité dite, jamais de repli silencieux", async (action, french, english) => {
    stubApi(() => ({ status: 503, body: { detail: "désactivé", code: "unavailable" } }));
    expect(await action(C, "p1", false, IDLE)).toEqual({ status: "error", message: french });
    expect(await action(C, "p1", true, IDLE)).toEqual({ status: "error", message: english });
  });

  it("autre refus (quota) : message de l'API", async () => {
    stubApi(() => ({ status: 429, body: { detail: "Plafond quotidien atteint.", code: "rate_limited" } }));
    expect(await attachments.requestAiProposalAction(C, "p1", false, IDLE)).toMatchObject({
      status: "error",
      message: "Plafond quotidien atteint.",
    });
  });
});

describe("application d'une proposition relue", () => {
  const reviewed = {
    entry_date: "2027-03-10",
    amount: "1 180 000",
    label: "Électricité mars",
    nature_account_id: NATURE,
    treasury_account_id: TREASURY,
    party_account_id: PARTY,
    vat_included: "on",
  };

  it.each([
    [{ operation: "VENTE_COMPTANT" }, fr.attachments.proposalOperationRequired],
    [{ operation: "ACHAT_COMPTANT", amount: "0" }, fr.guided.invalidAmount],
    [{ operation: "ACHAT_COMPTANT", entry_date: "10/03/2027" }, fr.guided.invalidDate],
  ])("saisie refusée sans appel (%j)", async (change, message) => {
    const sent = stubApi();
    expect(await attachments.applyAiProposalAction(C, "p1", 0, IDLE, form({ ...reviewed, ...change }))).toEqual({
      status: "error",
      message,
    });
    expect(sent).toEqual([]);
  });

  it("dépense payée : compte de trésorerie seul ; facture fournisseur : compte de tiers seul", async () => {
    const sent = stubApi(() => ({ status: 200, body: {} }));
    expect(await attachments.applyAiProposalAction(C, "p1", 0, IDLE, form({ ...reviewed, operation: "ACHAT_COMPTANT" }))).toEqual({
      status: "success",
      message: fr.attachments.proposalApplied,
    });
    await attachments.applyAiProposalAction(C, "p1", 0, IDLE, form({ ...reviewed, operation: "FACTURE_FOURNISSEUR" }));
    const common = {
      entry_date: "2027-03-10",
      amount: "1180000",
      label: "Électricité mars",
      reference: null,
      nature_account_id: NATURE,
      target_treasury_account_id: null,
      vat_included: true,
    };
    expect(sent).toEqual([
      {
        method: "POST",
        path: `${base}/attachments/p1/ai-proposal/apply`,
        body: { ...common, operation: "ACHAT_COMPTANT", treasury_account_id: TREASURY, party_account_id: null },
      },
      {
        method: "POST",
        path: `${base}/attachments/p1/ai-proposal/apply`,
        body: { ...common, operation: "FACTURE_FOURNISSEUR", treasury_account_id: null, party_account_id: PARTY },
      },
    ]);
  });

  it("écriture déjà validée : refus de l'API rendu", async () => {
    stubApi(() => ({ status: 409, body: { detail: "Écriture validée : contre-passez-la.", code: "conflict" } }));
    expect(
      await attachments.applyAiProposalAction(C, "p1", 0, IDLE, form({ ...reviewed, operation: "ACHAT_COMPTANT" })),
    ).toMatchObject({ status: "error", message: "Écriture validée : contre-passez-la." });
  });
});
