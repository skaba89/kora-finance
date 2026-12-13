/**
 * Assistant de migration : passage des propositions de l'API à des réglages explicites.
 * Aucune règle comptable ici : l'API relit le fichier et refait tous les contrôles.
 */
import type { components } from "@/lib/api/schema";

export type Inspection = components["schemas"]["InspectionOut"];
export type MappingConfig = components["schemas"]["MappingConfig"];
export type Simulation = components["schemas"]["SimulationOut"];
export type MappingProfile = components["schemas"]["ProfileOut"];
export type MappingRun = components["schemas"]["MappingRunOut"];
export type Kind = MappingConfig["kind"];
export type AmountMode = MappingConfig["amount_mode"];
export type DateFormat = NonNullable<MappingConfig["date_format"]>;
export type DecimalSeparator = MappingConfig["decimal_separator"];
export type ThousandsSeparator = MappingConfig["thousands_separator"];
export type Encoding = NonNullable<Inspection["encoding"]>;
export type Delimiter = NonNullable<Inspection["delimiter"]>;

export const FIELDS = ["journal", "entry", "date", "account", "label", "debit", "credit", "amount", "direction"] as const;
export type Field = (typeof FIELDS)[number];

export const DATE_FORMATS: DateFormat[] = ["DD/MM/YYYY", "MM/DD/YYYY", "YYYY-MM-DD", "DD/MM/YY", "YYYYMMDD", "DDMMYYYY"];
export const DECIMAL_SEPARATORS: DecimalSeparator[] = ["none", ",", "."];
export const THOUSANDS_SEPARATORS: ThousandsSeparator[] = ["none", "space", ".", ",", "'"];

/** Réglages en cours de saisie : une chaîne vide signale un choix encore à faire. */
export type Draft = {
  kind: Kind;
  columns: Partial<Record<Field, number>>;
  fixedJournal: string;
  entryKey: "journal_piece" | "journal_piece_date";
  dateFormat: DateFormat | "";
  amountMode: AmountMode;
  positiveIs: "debit" | "credit";
  debitValues: string;
  creditValues: string;
  decimal: DecimalSeparator | "";
  thousands: ThousandsSeparator | "";
  ignoreZeroRows: boolean;
  ignoreRowsWithoutAccount: boolean;
  aggregateAccounts: boolean;
  accounts: Record<string, string>;
  journals: Record<string, string>;
};

export function amountFields(mode: AmountMode): Field[] {
  if (mode === "debit_credit") return ["debit", "credit"];
  return mode === "signed" ? ["amount"] : ["amount", "direction"];
}

/** Champs à associer à une colonne pour ces réglages. */
export function requiredFields(draft: Pick<Draft, "kind" | "amountMode" | "fixedJournal">): Field[] {
  const amounts = amountFields(draft.amountMode);
  if (draft.kind === "opening_balance") return ["account", ...amounts];
  return [...(draft.fixedJournal ? [] : (["journal"] as const)), "entry", "date", "account", "label", ...amounts];
}

function usedFields(draft: Draft): Field[] {
  return draft.kind === "opening_balance" ? ["label", ...requiredFields(draft)] : requiredFields(draft);
}

/** Format de date, seulement si une unique lecture est possible. */
export function proposedDateFormat(inspection: Inspection, column: number | undefined): DateFormat | "" {
  const formats = column === undefined ? [] : (inspection.columns[column]?.date_formats ?? []);
  return formats.length === 1 ? formats[0]! : "";
}

/**
 * Séparateurs communs aux colonnes de montants, seulement s'ils sont uniques. Une colonne
 * vide ou sans séparateur est compatible avec tout : elle ne tranche rien.
 */
export function proposedAmountFormat(
  inspection: Inspection,
  columns: (number | undefined)[],
): { decimal: DecimalSeparator; thousands: ThousandsSeparator } | null {
  const formats = columns.flatMap((column) => (column === undefined ? [] : [inspection.columns[column]?.amount_formats ?? []]));
  if (formats.length === 0 || formats.some((candidates) => candidates.length === 0)) return null;
  const key = (format: { decimal_separator: string; thousands_separator: string }) =>
    `${format.decimal_separator} ${format.thousands_separator}`;
  const telling = formats.filter((candidates) => candidates.some((format) => key(format) !== "none none"));
  if (telling.length === 0) return { decimal: "none", thousands: "none" };
  const common = telling[0]!.filter((format) => telling.every((candidates) => candidates.some((other) => key(other) === key(format))));
  return common.length === 1 ? { decimal: common[0]!.decimal_separator, thousands: common[0]!.thousands_separator } : null;
}

function withProposedFormats(draft: Draft, inspection: Inspection): Draft {
  const amounts = amountFields(draft.amountMode).filter((field) => field !== "direction");
  const format = proposedAmountFormat(inspection, amounts.map((field) => draft.columns[field]));
  return {
    ...draft,
    dateFormat: proposedDateFormat(inspection, draft.columns.date),
    decimal: format?.decimal ?? "",
    thousands: format?.thousands ?? "",
  };
}

export function initialDraft(kind: Kind, inspection: Inspection): Draft {
  const columns = inspection.proposed_columns as Partial<Record<Field, number>>;
  const split = columns.debit !== undefined && columns.credit !== undefined;
  const amountMode: AmountMode =
    split || columns.amount === undefined ? "debit_credit" : columns.direction === undefined ? "signed" : "amount_direction";
  return withProposedFormats(
    {
      kind,
      columns: { ...columns },
      fixedJournal: "",
      entryKey: "journal_piece",
      dateFormat: "",
      amountMode,
      positiveIs: "debit",
      debitValues: "D",
      creditValues: "C",
      decimal: "",
      thousands: "",
      ignoreZeroRows: false,
      ignoreRowsWithoutAccount: false,
      aggregateAccounts: false,
      accounts: {},
      journals: {},
    },
    inspection,
  );
}

/** Changement de colonne : les formats proposés suivent la nouvelle colonne. */
export function selectColumn(draft: Draft, inspection: Inspection, field: Field, column: number | undefined): Draft {
  const next = { ...draft, columns: { ...draft.columns, [field]: column } };
  return field === "date" || field === "amount" || field === "debit" || field === "credit"
    ? keepChosen(withProposedFormats(next, inspection), draft, field)
    : next;
}

function keepChosen(next: Draft, previous: Draft, field: Field): Draft {
  return field === "date"
    ? { ...next, decimal: previous.decimal, thousands: previous.thousands }
    : { ...next, dateFormat: previous.dateFormat };
}

export function selectAmountMode(draft: Draft, inspection: Inspection, amountMode: AmountMode): Draft {
  return { ...withProposedFormats({ ...draft, amountMode }, inspection), dateFormat: draft.dateFormat };
}

/**
 * Profil appliqué à un fichier : les colonnes sont retrouvées par leur en-tête exact, et
 * `missing` nomme celles qui manquent (jamais remplacées par leur ancienne position).
 */
export function draftFromConfig(config: MappingConfig, inspection: Inspection): { draft: Draft; missing: string[] } {
  const columns: Partial<Record<Field, number>> = {};
  const missing: string[] = [];
  for (const field of FIELDS) {
    const wanted = config.columns[field];
    if (!wanted) continue;
    const same = inspection.columns[wanted.index]?.header === wanted.header;
    const matches = inspection.columns.filter((column) => column.header === wanted.header);
    if (same) columns[field] = wanted.index;
    else if (matches.length === 1) columns[field] = matches[0]!.index;
    else missing.push(wanted.header);
  }
  return {
    missing,
    draft: {
      kind: config.kind,
      columns,
      fixedJournal: config.fixed_journal ?? "",
      entryKey: config.entry_key,
      dateFormat: config.date_format ?? "",
      amountMode: config.amount_mode,
      positiveIs: config.positive_is,
      debitValues: config.debit_values.join(", "),
      creditValues: config.credit_values.join(", "),
      decimal: config.decimal_separator,
      thousands: config.thousands_separator,
      ignoreZeroRows: config.ignore_zero_rows,
      ignoreRowsWithoutAccount: config.ignore_rows_without_account,
      aggregateAccounts: config.aggregate_accounts,
      accounts: { ...config.accounts },
      journals: { ...config.journals },
    },
  };
}

const values = (text: string) => text.split(",").map((value) => value.trim()).filter(Boolean);

export type Missing = Field | "date_format" | "amount_format" | "directions";

/** Réglages complets pour l'API, ou liste des choix qui manquent. */
export function buildConfig(draft: Draft, inspection: Inspection): { config: MappingConfig; missing: [] } | { config: null; missing: Missing[] } {
  const missing: Missing[] = requiredFields(draft).filter((field) => draft.columns[field] === undefined);
  const journal = draft.kind === "journal";
  if (journal && draft.dateFormat === "") missing.push("date_format");
  if (draft.decimal === "" || draft.thousands === "") missing.push("amount_format");
  const directions = draft.amountMode === "amount_direction";
  const debitValues = directions ? values(draft.debitValues) : [];
  const creditValues = directions ? values(draft.creditValues) : [];
  if (directions && (debitValues.length === 0 || creditValues.length === 0)) missing.push("directions");
  if (missing.length > 0 || draft.decimal === "" || draft.thousands === "") return { config: null, missing };
  const columns: MappingConfig["columns"] = {};
  for (const field of usedFields(draft)) {
    const index = draft.columns[field];
    if (index !== undefined) columns[field] = { index, header: inspection.columns[index]?.header ?? "" };
  }
  return {
    missing: [],
    config: {
      version: 1,
      kind: draft.kind,
      read: {
        encoding: inspection.encoding,
        delimiter: inspection.delimiter,
        sheet: inspection.sheet,
        header_row: inspection.header_row,
      },
      columns,
      fixed_journal: journal && draft.fixedJournal ? draft.fixedJournal : null,
      entry_key: draft.entryKey,
      date_format: journal && draft.dateFormat !== "" ? draft.dateFormat : null,
      amount_mode: draft.amountMode,
      positive_is: draft.positiveIs,
      debit_values: debitValues,
      credit_values: creditValues,
      decimal_separator: draft.decimal,
      thousands_separator: draft.thousands,
      ignore_zero_rows: draft.ignoreZeroRows,
      ignore_rows_without_account: draft.ignoreRowsWithoutAccount,
      aggregate_accounts: !journal && draft.aggregateAccounts,
      accounts: filled(draft.accounts),
      journals: journal ? filled(draft.journals) : {},
    },
  };
}

function filled(choices: Record<string, string>): Record<string, string> {
  return Object.fromEntries(Object.entries(choices).filter(([, target]) => target !== ""));
}

/** Comptes imputables : un compte qui a des sous-comptes n'est pas proposé. */
export function imputableAccounts<T extends { number: string }>(accounts: T[]): T[] {
  const sorted = [...accounts].sort((a, b) => (a.number < b.number ? -1 : 1));
  return sorted.filter((account, index) => !sorted[index + 1]?.number.startsWith(account.number));
}

/** Anomalies regroupées par code : effectif et premières lignes concernées. */
export function groupIssues(issues: { row: number; code: string }[], shownRows = 10): { code: string; count: number; rows: number[] }[] {
  const groups = new Map<string, { code: string; count: number; rows: number[] }>();
  for (const { row, code } of issues) {
    const group = groups.get(code) ?? { code, count: 0, rows: [] };
    group.count += 1;
    if (group.rows.length < shownRows) group.rows.push(row);
    groups.set(code, group);
  }
  return [...groups.values()].sort((a, b) => b.count - a.count);
}
