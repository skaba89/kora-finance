import { describe, expect, it } from "vitest";

import {
  buildConfig,
  draftFromConfig,
  groupIssues,
  imputableAccounts,
  initialDraft,
  type Inspection,
  proposedAmountFormat,
  type MappingConfig,
  selectAmountMode,
  selectColumn,
} from "@/lib/import-mapping";

type Column = Inspection["columns"][number];
const PLAIN = [{ decimal_separator: "none", thousands_separator: "none" }] as Column["amount_formats"];
const SPACED = [{ decimal_separator: ",", thousands_separator: "space" }] as Column["amount_formats"];

function inspection(columns: Partial<Column>[], proposed: Inspection["proposed_columns"]): Inspection {
  return {
    encoding: "cp1252",
    encoding_certain: false,
    delimiter: ";",
    delimiter_certain: true,
    sheet: 0,
    sheets: [],
    header_row: 3,
    rows: 4,
    columns: columns.map((column, index) => ({ index, header: `C${index}`, samples: [], date_formats: [], amount_formats: [], ...column })),
    proposed_columns: proposed,
  };
}

const JOURNAL = inspection(
  [
    { header: "Jnl" },
    { header: "Pièce" },
    { header: "Date", date_formats: ["DD/MM/YYYY"] },
    { header: "Compte" },
    { header: "Libellé" },
    { header: "Débit", amount_formats: SPACED },
    { header: "Crédit", amount_formats: PLAIN },
  ],
  { journal: 0, entry: 1, date: 2, account: 3, label: 4, debit: 5, credit: 6 },
);

describe("propositions de l'assistant de migration", () => {
  it("reprend une lecture sans ambiguïté et produit des réglages explicites", () => {
    const { config, missing } = buildConfig(initialDraft("journal", JOURNAL), JOURNAL);
    expect(missing).toEqual([]);
    expect(config).toMatchObject({
      date_format: "DD/MM/YYYY",
      decimal_separator: ",",
      thousands_separator: "space",
      read: { encoding: "cp1252", delimiter: ";", header_row: 3 },
      columns: { debit: { index: 5, header: "Débit" } },
      fixed_journal: null,
    });
  });

  it("laisse vides la date et les séparateurs ambigus", () => {
    const ambiguous = inspection(
      JOURNAL.columns.map((column) =>
        column.header === "Date"
          ? { ...column, date_formats: ["DD/MM/YYYY", "MM/DD/YYYY"] }
          : column.header === "Débit"
            ? { ...column, amount_formats: [{ decimal_separator: ".", thousands_separator: "none" }, { decimal_separator: "none", thousands_separator: "." }] }
            : column,
      ),
      JOURNAL.proposed_columns,
    );
    const built = buildConfig(initialDraft("journal", ambiguous), ambiguous);
    expect(built.config).toBeNull();
    expect(built.missing).toEqual(["date_format", "amount_format"]);
  });

  it("ne propose rien pour une colonne de montants illisible", () => {
    expect(proposedAmountFormat(JOURNAL, [3])).toBeNull();
    expect(proposedAmountFormat(JOURNAL, [6])).toEqual({ decimal: "none", thousands: "none" });
    expect(proposedAmountFormat(JOURNAL, [])).toBeNull();
  });

  it("recalcule le seul format concerné quand une colonne change", () => {
    const chosen = { ...initialDraft("journal", JOURNAL), dateFormat: "YYYYMMDD" as const };
    const moved = selectColumn(chosen, JOURNAL, "debit", undefined);
    expect(moved.dateFormat).toBe("YYYYMMDD");
    expect(buildConfig(moved, JOURNAL).missing).toEqual(["debit"]);
    const signed = selectAmountMode(chosen, JOURNAL, "signed");
    expect(signed.dateFormat).toBe("YYYYMMDD");
    expect(buildConfig(signed, JOURNAL).missing).toEqual(["amount", "amount_format"]);
  });

  it("n'exige ni journal, ni date, ni pièce pour une balance", () => {
    const balance = inspection(
      [{ header: "Compte" }, { header: "Solde", amount_formats: PLAIN }],
      { account: 0, amount: 1 },
    );
    const draft = initialDraft("opening_balance", balance);
    expect(draft.amountMode).toBe("signed");
    const { config } = buildConfig(draft, balance);
    expect(Object.keys(config?.columns ?? {}).sort()).toEqual(["account", "amount"]);
    expect(config?.date_format).toBeNull();
  });
});

describe("profils de correspondance", () => {
  const saved = buildConfig(
    { ...initialDraft("journal", JOURNAL), accounts: { "57100": "571", vide: "" } },
    JOURNAL,
  ).config as MappingConfig;

  it("retrouve les colonnes par leur en-tête quand elles ont bougé", () => {
    const moved = inspection([...JOURNAL.columns].reverse().map(({ header, date_formats, amount_formats }) => ({ header, date_formats, amount_formats })), {});
    const { draft, missing } = draftFromConfig(saved, moved);
    expect(missing).toEqual([]);
    expect(draft.columns).toMatchObject({ credit: 0, debit: 1, journal: 6 });
    expect(draft.accounts).toEqual({ "57100": "571" });
  });

  it("nomme les colonnes disparues au lieu de lire leur ancienne position", () => {
    const other = inspection(
      JOURNAL.columns.map((column) => (column.header === "Débit" ? { ...column, header: "Montant" } : column)),
      {},
    );
    const { draft, missing } = draftFromConfig(saved, other);
    expect(missing).toEqual(["Débit"]);
    expect(draft.columns.debit).toBeUndefined();
  });
});

describe("aides d'affichage", () => {
  it("écarte les comptes de regroupement", () => {
    const accounts = ["57", "571", "5711", "572", "101"].map((number) => ({ number }));
    expect(imputableAccounts(accounts).map(({ number }) => number)).toEqual(["101", "5711", "572"]);
  });

  it("regroupe les anomalies par code, les plus nombreuses d'abord", () => {
    expect(groupIssues([{ row: 2, code: "a" }, { row: 3, code: "b" }, { row: 4, code: "b" }], 1)).toEqual([
      { code: "b", count: 2, rows: [3] },
      { code: "a", count: 1, rows: [2] },
    ]);
  });
});
