/**
 * Synthèse « Pilotage » du tableau de bord (L13) : calcul pur, sans montant
 * flottant. Chaque indicateur n'apparaît que si sa source est disponible
 * (permission et module actif) ; aucune valeur n'est inventée.
 */

export type Tone = "danger" | "warning" | "ok" | "neutral";

export type SteeringItem = {
  id: "budgets" | "analytique" | "immobilisations";
  tone: Tone;
  value: string;
  message: string;
  href: string;
};

type BudgetRow = { pace: "exceeded" | "ahead" | "on_track" };

/** Budget et réalisé mensuels (V07e), montants en chaînes de chiffres. */
export type MonthlyBudgets = {
  months: readonly string[];
  rows: readonly { months: readonly { month: string; actual: string; budget: string }[] }[];
};

/**
 * L13b : nombre de comptes dont le réalisé du mois `currentMonth` (AAAA-MM) dépasse
 * le budget du mois. `null` si la donnée manque ou si le mois est hors exercice :
 * rien n'est alors signalé. Comparaison en BigInt, sans flottant.
 */
export function overMonthlyBudget(monthly: MonthlyBudgets | null, currentMonth: string): number | null {
  if (monthly === null || !monthly.months.includes(currentMonth)) return null;
  let count = 0;
  for (const row of monthly.rows) {
    const cell = row.months.find(item => item.month === currentMonth);
    if (cell && BigInt(cell.actual) > BigInt(cell.budget)) count += 1;
  }
  return count;
}

export type SteeringInput = {
  base: string;
  english: boolean;
  budgets: readonly BudgetRow[] | null;
  /** Comptes au-dessus du budget du mois en cours (null : non disponible). */
  overMonth?: number | null;
  analytics: { pending: number; total: number } | null;
  assets: { count: number; depreciableBase: string } | null;
};

export function steeringItems({ base, english, budgets, overMonth = null, analytics, assets }: SteeringInput): SteeringItem[] {
  const tr = (fr: string, en: string) => (english ? en : fr);
  const items: SteeringItem[] = [];
  if (budgets !== null) {
    const exceeded = budgets.filter(row => row.pace === "exceeded").length;
    const ahead = budgets.filter(row => row.pace === "ahead").length;
    let tone: Tone = "ok";
    let message = tr("Tous les budgets sont conformes au rythme de l'exercice.", "All budgets are on track for the fiscal year.");
    if (budgets.length === 0) {
      tone = "neutral";
      message = tr("Aucun budget pour cet exercice.", "No budget for this fiscal year.");
    } else if (exceeded > 0) {
      tone = "danger";
      message = ahead > 0
        ? tr(`${exceeded} dépassé(s), ${ahead} à rythme élevé.`, `${exceeded} exceeded, ${ahead} ahead of pace.`)
        : tr(`${exceeded} budget(s) dépassé(s).`, `${exceeded} budget(s) exceeded.`);
    } else if (ahead > 0) {
      tone = "warning";
      message = tr(`${ahead} budget(s) consommé(s) plus vite que prévu.`, `${ahead} budget(s) used faster than planned.`);
    }
    if (budgets.length > 0 && overMonth !== null && overMonth > 0) {
      if (tone === "ok") {
        tone = "warning";
        message = tr(`${overMonth} compte(s) au-dessus du budget du mois.`, `${overMonth} account(s) above this month's budget.`);
      } else {
        message += tr(` ${overMonth} compte(s) au-dessus du budget du mois.`, ` ${overMonth} account(s) above this month's budget.`);
      }
    }
    items.push({ id: "budgets", tone, value: `${budgets.length - exceeded - ahead} / ${budgets.length}`, message, href: `${base}/budgets` });
  }
  if (analytics !== null) {
    const allocated = analytics.total - analytics.pending;
    items.push({
      id: "analytique",
      tone: analytics.total === 0 ? "neutral" : analytics.pending === 0 ? "ok" : "warning",
      value: `${allocated} / ${analytics.total}`,
      message: analytics.pending === 0
        ? tr("Toutes les lignes de charges et produits sont ventilées.", "All expense and income lines are allocated.")
        : tr(`${analytics.pending} ligne(s) à ventiler.`, `${analytics.pending} line(s) to allocate.`),
      href: analytics.pending === 0 ? `${base}/analytique` : `${base}/analytique?filtre=a-ventiler`,
    });
  }
  if (assets !== null) {
    items.push({
      id: "immobilisations",
      tone: "neutral",
      value: String(assets.count),
      message: assets.count === 0
        ? tr("Aucune immobilisation inscrite.", "No fixed asset recorded.")
        : tr(`Base amortissable : ${assets.depreciableBase}.`, `Depreciable base: ${assets.depreciableBase}.`),
      href: `${base}/immobilisations`,
    });
  }
  return items;
}
