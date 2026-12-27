import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { CounterpartSuggestion } from "@/lib/actions/treasury";
import { fr } from "@/lib/i18n/fr";

const suggest = vi.hoisted(() => vi.fn());
vi.mock("@/lib/actions/treasury", () => ({ suggestCounterpartsAction: suggest }));

const { CounterpartField } = await import("./counterpart-field");

const labels = {
  label: fr.treasury.label,
  counterpart: fr.treasury.counterpart,
  counterpartHint: fr.treasury.counterpartHint,
  ...fr.treasury.suggestions,
};
const accounts = [
  { value: "a605", label: "605100 — Électricité" },
  { value: "a622", label: "622200 — Loyers" },
];
const loyer: CounterpartSuggestion = {
  account_id: "a622",
  account_number: "622200",
  account_label: "Loyers",
  example_date: "2027-01-31",
  example_label: "LOYER JANVIER",
  similarity: 0.9,
  uses: 4,
};

function setup() {
  render(
    <form>
      <select name="kind" aria-label="Type" defaultValue="RETRAIT">
        <option value="">—</option>
        <option value="DEPOT">Dépôt</option>
        <option value="RETRAIT">Retrait</option>
      </select>
      <CounterpartField companyId="c1" accounts={accounts} locale="fr" labels={labels} />
      <button type="reset">Effacer</button>
    </form>,
  );
}

function type(value: string) {
  const input = screen.getByLabelText(fr.treasury.label);
  fireEvent.input(input, { target: { value } });
}

async function wait(ms: number) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

beforeEach(() => {
  vi.useFakeTimers();
  suggest.mockReset();
});
afterEach(() => {
  vi.useRealTimers();
});

describe("contrepartie suggérée par l'historique du dossier (L5b)", () => {
  it("une seule demande, 400 ms après la dernière frappe, avec libellé rogné et type", async () => {
    suggest.mockResolvedValue({ status: "ok", items: [loyer] });
    setup();
    type("loy");
    await wait(200);
    type("  loyer fév  ");
    await wait(399);
    expect(suggest).not.toHaveBeenCalled();
    await wait(1);
    expect(suggest).toHaveBeenCalledExactlyOnceWith("c1", "loyer fév", "RETRAIT");
    expect(screen.getByRole("region", { name: fr.treasury.suggestions.title })).toHaveTextContent(
      "4 mouvement(s) semblable(s) · ex. « LOYER JANVIER » du",
    );
  });

  it("libellé trop court : aucune demande", async () => {
    setup();
    type("ab");
    await wait(1000);
    expect(suggest).not.toHaveBeenCalled();
  });

  it("« Utiliser » sélectionne le compte sans enregistrer ; il reste modifiable", async () => {
    suggest.mockResolvedValue({ status: "ok", items: [loyer] });
    setup();
    type("loyer");
    await wait(400);
    const select = screen.getByLabelText(fr.treasury.counterpart) as HTMLSelectElement;
    expect(select.value).not.toBe("a622");
    fireEvent.click(screen.getByRole("button", { name: "Utiliser 622200 Loyers" }));
    expect(select.value).toBe("a622");
    expect(screen.getByText("Compte 622200 — Loyers sélectionné : vous pouvez encore le changer.")).toBeInTheDocument();
  });

  it("panne du serveur : message explicite, saisie manuelle possible", async () => {
    suggest.mockRejectedValue(new Error("réseau"));
    setup();
    type("loyer");
    await wait(400);
    expect(screen.getByText(fr.treasury.suggestions.error)).toBeInTheDocument();
    expect(screen.getByLabelText(fr.treasury.counterpart)).toBeEnabled();
  });

  it("réponse périmée ignorée : seule la dernière demande s'affiche", async () => {
    let first: (value: unknown) => void = () => {};
    suggest
      .mockImplementationOnce(() => new Promise((resolve) => (first = resolve)))
      .mockResolvedValueOnce({ status: "ok", items: [] });
    setup();
    type("loyer");
    await wait(400);
    type("électricité");
    await wait(400);
    await act(async () => first({ status: "ok", items: [loyer] }));
    expect(screen.queryByRole("region", { name: fr.treasury.suggestions.title })).toBeNull();
  });

  it("changement de type : nouvelle demande ; formulaire réinitialisé : suggestions effacées", async () => {
    suggest.mockResolvedValue({ status: "ok", items: [loyer] });
    setup();
    type("loyer");
    await wait(400);
    fireEvent.change(screen.getByLabelText("Type"), { target: { value: "DEPOT" } });
    await wait(400);
    expect(suggest).toHaveBeenLastCalledWith("c1", "loyer", "DEPOT");
    expect(screen.getByRole("region", { name: fr.treasury.suggestions.title })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Effacer" }));
    expect(screen.queryByRole("region", { name: fr.treasury.suggestions.title })).toBeNull();
  });
});
