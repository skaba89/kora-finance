import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { fr } from "@/lib/i18n/fr";

vi.mock("@/lib/actions/sales", () => ({
  allocatePaymentAction: vi.fn(),
  deletePaymentAction: vi.fn(),
  deleteRefundAction: vi.fn(),
  postAllocationEntryAction: vi.fn(),
  postPaymentEntryAction: vi.fn(),
  postRefundEntryAction: vi.fn(),
  refundPaymentAction: vi.fn(),
}));

const { SalesPaymentsTable } = await import("./sales-payments-table");
type Props = Parameters<typeof SalesPaymentsTable>[0];

// Acompte de 50 000 GNF non affecté, non comptabilisé : toutes les actions
// d'encaissement (affecter, rembourser, supprimer) sont possibles.
const payments = {
  items: [
    {
      id: "p1",
      paid_on: "2026-12-31",
      method: "CASH",
      amount: "50000",
      currency: "GNF",
      unallocated: 50000,
      allocations: [],
      refunds: [],
      reference: null,
      entry_id: null,
    },
  ],
  total: 1,
} as unknown as Props["payments"];
const documents = { items: [], total: 0 } as unknown as Props["documents"];

const show = (collect: boolean) =>
  render(
    <SalesPaymentsTable companyId="c1" payments={payments} documents={documents} t={fr} collect={collect} canPost={false} />,
  );

describe("encaissements clients : actions réservées à sales:collect", () => {
  it("avec sales:collect, affecter, rembourser et supprimer sont proposés", () => {
    show(true);
    expect(screen.getAllByText(fr.sales.allocateAction).length).toBeGreaterThan(0);
    expect(screen.getAllByText(fr.sales.refundAction).length).toBeGreaterThan(0);
    expect(screen.getByRole("button", { name: fr.common.remove })).toBeTruthy();
  });

  it("sans sales:collect (lecture seule), aucune action d'encaissement", () => {
    show(false);
    expect(screen.queryByText(fr.sales.allocateAction)).toBeNull();
    expect(screen.queryByText(fr.sales.refundAction)).toBeNull();
    expect(screen.queryByRole("button", { name: fr.common.remove })).toBeNull();
  });
});
