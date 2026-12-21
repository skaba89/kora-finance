/**
 * Synthèse « Pilotage » du tableau de bord (L13) : calcul pur, sans montant
 * flottant. Chaque indicateur n'apparaît que si sa source est disponible
 * (permission et module actif) ; aucune valeur n'est inventée.
 */

export type Tone = "danger" | "warning" | "ok" | "neutral";

export type SteeringItem = {
  id: "budgets" | "engagements" | "recouvrement" | "fournisseurs" | "marge" | "bfr" | "analytique" | "immobilisations";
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
  /** L08 : budgets vus par les achats (L04), null sans droit de lecture des achats. */
  commitments?: Commitments | null;
  /** F05 : recouvrement (B-4), null sans droit de lecture des ventes ou module inactif. */
  collections?: Collections | null;
  /** F05b : dettes fournisseurs (DPO), null sans droit de lecture des achats ou module inactif. */
  payables?: Payables | null;
  /** F05d : marge commerciale et BFR (postes des états), null sans droit de lecture des écritures. */
  indicators?: Indicators | null;
  analytics: { pending: number; total: number } | null;
  assets: { count: number; depreciableBase: string } | null;
};

/**
 * L08 : un budget peut être conforme au grand livre et déjà consommé par des bons
 * de commande approuvés. Le niveau vient de l'API (réalisé + engagé, seuil de la
 * règle d'approbation en vigueur) ; montants en chaînes de chiffres, sommes en BigInt.
 */
export type Commitments = {
  items: readonly { level: "ok" | "alert" | "exceeded"; committed: string; pending: string }[];
  budgetAlertBp: number;
  /** Formate une somme d'unités mineures dans la devise du dossier. */
  format: (amount: bigint) => string;
};

function commitmentItem(base: string, tr: (fr: string, en: string) => string, data: Commitments): SteeringItem | null {
  const committed = data.items.reduce((sum, row) => sum + BigInt(row.committed), 0n);
  const pending = data.items.reduce((sum, row) => sum + BigInt(row.pending), 0n);
  // Sans aucun bon engagé ni soumis, l'indicateur répéterait celui des budgets.
  if (committed === 0n && pending === 0n) return null;
  const exceeded = data.items.filter(row => row.level === "exceeded").length;
  const alert = data.items.filter(row => row.level === "alert").length;
  const threshold = `${data.budgetAlertBp / 100}`.replace(".", tr(",", "."));
  const amounts = tr(
    `Engagé non comptabilisé : ${data.format(committed)} ; en attente d'approbation : ${data.format(pending)}.`,
    `Committed, not yet posted: ${data.format(committed)}; awaiting approval: ${data.format(pending)}.`,
  );
  let tone: Tone = "ok";
  let status = tr(`Aucun budget au-delà du seuil d'alerte (${threshold} %).`, `No budget beyond the alert threshold (${threshold}%).`);
  if (exceeded > 0) {
    tone = "danger";
    status = tr(`${exceeded} budget(s) dépassé(s) en comptant les engagements.`, `${exceeded} budget(s) exceeded including commitments.`);
    if (alert > 0) status += tr(` ${alert} au-delà du seuil d'alerte.`, ` ${alert} beyond the alert threshold.`);
  } else if (alert > 0) {
    tone = "warning";
    status = tr(`${alert} budget(s) au-delà du seuil d'alerte (${threshold} %).`, `${alert} budget(s) beyond the alert threshold (${threshold}%).`);
  }
  return {
    id: "engagements",
    tone,
    value: `${data.items.length - exceeded - alert} / ${data.items.length}`,
    message: `${status} ${amounts}`,
    href: `${base}/achats/budgets`,
  };
}

/**
 * F05 : indicateurs de recouvrement (B-4) tels que calculés par l'API (DSO borné à la
 * fenêtre, part échue en points de base). Aucun calcul de montant ici : les montants
 * sont seulement formatés. Aucun seuil d'alerte n'est inventé : un encours échu
 * avertit, sans qualifier de « critique ».
 */
export type Collections = {
  dsoDays: number;
  lookbackDays: number;
  outstanding: string;
  overdue: string;
  overdueShareBp: number;
  billed: string;
  /** Formate une somme d'unités mineures dans la devise du dossier. */
  format: (amount: bigint) => string;
};

function collectionItem(base: string, tr: (fr: string, en: string) => string, data: Collections): SteeringItem | null {
  const outstanding = BigInt(data.outstanding);
  const overdue = BigInt(data.overdue);
  // Ni encours ni facturation sur la fenêtre : rien à piloter, l'indicateur serait vide.
  if (outstanding === 0n && BigInt(data.billed) === 0n) return null;
  const share = `${data.overdueShareBp / 100}`.replace(".", tr(",", "."));
  const status = overdue > 0n
    ? tr(
      `Encours : ${data.format(outstanding)}, dont ${data.format(overdue)} échu (${share} %).`,
      `Outstanding: ${data.format(outstanding)}, of which ${data.format(overdue)} overdue (${share}%).`,
    )
    : tr(`Encours : ${data.format(outstanding)}, aucune facture échue.`, `Outstanding: ${data.format(outstanding)}, no overdue invoice.`);
  return {
    id: "recouvrement",
    tone: overdue > 0n ? "warning" : "ok",
    value: tr(`${data.dsoDays} j`, `${data.dsoDays} d`),
    message: `${status} ${tr(`DSO mesuré sur ${data.lookbackDays} jours.`, `DSO measured over ${data.lookbackDays} days.`)}`,
    href: `${base}/ventes?vue=recouvrement`,
  };
}

/**
 * F05b : dettes fournisseurs (DPO) telles que calculées par l'API, même formule que
 * le DSO. Montants en chaînes de chiffres, seulement formatés. Une dette échue
 * avertit (pénalités, relation fournisseur) sans seuil de criticité inventé ; la
 * conformité aux délais légaux n'est pas qualifiée ici.
 */
export type Payables = {
  dpoDays: number;
  lookbackDays: number;
  outstanding: string;
  overdue: string;
  overdueShareBp: number;
  purchased: string;
  /** Formate une somme d'unités mineures dans la devise du dossier. */
  format: (amount: bigint) => string;
};

function payablesItem(base: string, tr: (fr: string, en: string) => string, data: Payables): SteeringItem | null {
  const outstanding = BigInt(data.outstanding);
  const overdue = BigInt(data.overdue);
  // Ni dette ni achat sur la fenêtre : rien à piloter.
  if (outstanding === 0n && BigInt(data.purchased) === 0n) return null;
  const share = `${data.overdueShareBp / 100}`.replace(".", tr(",", "."));
  const status = overdue > 0n
    ? tr(
      `Dettes fournisseurs : ${data.format(outstanding)}, dont ${data.format(overdue)} échu (${share} %).`,
      `Supplier payables: ${data.format(outstanding)}, of which ${data.format(overdue)} overdue (${share}%).`,
    )
    : tr(`Dettes fournisseurs : ${data.format(outstanding)}, aucune facture échue.`, `Supplier payables: ${data.format(outstanding)}, no overdue invoice.`);
  return {
    id: "fournisseurs",
    tone: overdue > 0n ? "warning" : "ok",
    value: tr(`${data.dpoDays} j`, `${data.dpoDays} d`),
    message: `${status} ${tr(`DPO mesuré sur ${data.lookbackDays} jours.`, `DPO measured over ${data.lookbackDays} days.`)}`,
    href: `${base}/achats#echeancier`,
  };
}

/**
 * F05d : marge commerciale et BFR lus sur les postes SYSCOHADA des états financiers
 * (XA = TA − RA − RB ; BFR = actif circulant BK − passif circulant DP). Aucun regroupement
 * propre au pilotage ; affectations des comptes à valider par un expert-comptable guinéen.
 * Montants en chaînes (unités mineures), calculs en BigInt.
 */
export type Indicators = {
  salesOfGoods: string;
  commercialMargin: string;
  currentAssets: string;
  currentLiabilities: string;
  workingCapitalNeed: string;
  /** Tous les comptes mouvementés sont affectés à un poste des états. */
  complete: boolean;
  format: (amount: bigint) => string;
};

/** Part en pour mille tronquée, affichée avec une décimale (« 40,0 »), ou null si base nulle. */
function shareOf(part: bigint, base: bigint, decimal: string): string | null {
  if (base <= 0n) return null;
  const negative = part < 0n;
  const permille = ((negative ? -part : part) * 1000n) / base;
  return `${negative ? "-" : ""}${permille / 10n}${decimal}${permille % 10n}`;
}

function indicatorItems(base: string, tr: (fr: string, en: string) => string, data: Indicators): SteeringItem[] {
  const items: SteeringItem[] = [];
  const href = `${base}/etats-financiers`;
  const unmapped = data.complete ? "" : tr(" Des comptes ne sont affectés à aucun poste : voir les états financiers.", " Some accounts are not mapped to any line: see the financial statements.");
  const sales = BigInt(data.salesOfGoods);
  const margin = BigInt(data.commercialMargin);
  if (sales !== 0n || margin !== 0n) {
    const share = shareOf(margin, sales, tr(",", "."));
    items.push({
      id: "marge",
      tone: !data.complete || margin < 0n ? "warning" : "ok",
      value: share === null ? data.format(margin) : `${share} %`,
      message: tr(
        `Marge commerciale : ${data.format(margin)} sur ${data.format(sales)} de ventes de marchandises (poste XA).`,
        `Commercial margin: ${data.format(margin)} on ${data.format(sales)} of goods sold (line XA).`,
      ) + unmapped,
      href,
    });
  }
  const assets = BigInt(data.currentAssets);
  const liabilities = BigInt(data.currentLiabilities);
  if (assets !== 0n || liabilities !== 0n) {
    const need = BigInt(data.workingCapitalNeed);
    items.push({
      id: "bfr",
      tone: data.complete ? "neutral" : "warning",
      value: data.format(need),
      message: (need >= 0n
        ? tr(
          `Besoin de financement du cycle : actif circulant ${data.format(assets)}, passif circulant ${data.format(liabilities)}.`,
          `Operating cycle funding need: current assets ${data.format(assets)}, current liabilities ${data.format(liabilities)}.`,
        )
        : tr(
          `Ressource en fonds de roulement : le passif circulant (${data.format(liabilities)}) dépasse l'actif circulant (${data.format(assets)}).`,
          `Working capital surplus: current liabilities (${data.format(liabilities)}) exceed current assets (${data.format(assets)}).`,
        )) + unmapped,
      href,
    });
  }
  return items;
}

export function steeringItems({ base, english, budgets, overMonth = null, commitments = null, collections = null, payables = null, indicators = null, analytics, assets }: SteeringInput): SteeringItem[] {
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
  if (commitments !== null) {
    const item = commitmentItem(base, tr, commitments);
    if (item !== null) items.push(item);
  }
  if (collections !== null) {
    const item = collectionItem(base, tr, collections);
    if (item !== null) items.push(item);
  }
  if (payables !== null) {
    const item = payablesItem(base, tr, payables);
    if (item !== null) items.push(item);
  }
  if (indicators !== null) items.push(...indicatorItems(base, tr, indicators));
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
