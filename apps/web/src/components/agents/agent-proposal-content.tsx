import Link from "next/link";
import type { ReactNode } from "react";

import { formatDate, formatMoney } from "@/lib/format";
import type { Locale } from "@/lib/i18n/config";
import type { Dictionary } from "@/lib/i18n/server";
import { interpolate } from "@/lib/i18n/interpolate";

/**
 * Affichage lisible des propositions des agents A05–A08 (A10) : chaque nature a sa vue,
 * construite à partir des champs structurés (jamais des textes en français du
 * contenu). Le contenu est contrôlé champ par champ : une forme inattendue (agent plus
 * récent, donnée abîmée) retombe sur le contenu brut, jamais sur un écran vide ni sur
 * une valeur inventée. Les montants sont des chaînes de chiffres, rendues par
 * `formatMoney`, sans aucun calcul ici. Les liens visent les écrans du dossier.
 */

type View = Dictionary["aiAgents"]["view"];
type Json = Record<string, unknown>;

export type ProposalContentProps = {
  kind: string;
  payload: Json;
  companyId: string;
  currency: string;
  locale: Locale;
  view: View;
};

class Shape extends Error {}

function rec(value: unknown): Json {
  if (typeof value !== "object" || value === null || Array.isArray(value)) throw new Shape();
  return value as Json;
}

function list(value: unknown): unknown[] {
  if (!Array.isArray(value)) throw new Shape();
  return value;
}

function str(value: unknown): string {
  if (typeof value !== "string") throw new Shape();
  return value;
}

function optStr(value: unknown): string | null {
  return value === null || value === undefined ? null : str(value);
}

function num(value: unknown): number {
  if (typeof value !== "number" || !Number.isInteger(value)) throw new Shape();
  return value;
}

function amount(value: unknown): string {
  const digits = str(value);
  if (!/^-?(0|[1-9]\d*)$/.test(digits)) throw new Shape();
  return digits;
}

function key<T extends Record<string, string>>(labels: T, value: unknown): string {
  const code = str(value);
  return (labels as Record<string, string | undefined>)[code] ?? code;
}

type Ctx = Omit<ProposalContentProps, "kind" | "payload">;

const money = (ctx: Ctx, value: unknown, currency?: string) =>
  formatMoney(amount(value), currency ?? ctx.currency, ctx.locale);

const date = (ctx: Ctx, value: unknown) => formatDate(str(value), ctx.locale);

const href = (ctx: Ctx, source: unknown) => {
  const path = str(source);
  if (path !== "" && !/^[a-z0-9-]+(\/[a-z0-9-]+)*$/.test(path)) throw new Shape();
  return path === "" ? `/dossiers/${ctx.companyId}` : `/dossiers/${ctx.companyId}/${path}`;
};

// Composant d'affichage seulement : tout ce qui peut échouer (lien, montant) est calculé
// par l'appelant, dans la vue, pour que le repli sur le contenu brut le rattrape.
function Section({ title, link, ctx, children }: { title: string; link?: string; ctx: Ctx; children: ReactNode }) {
  return (
    <section className="space-y-1">
      <h3 className="flex flex-wrap items-baseline gap-2 font-medium text-sm">
        {title}
        {link !== undefined ? (
          <Link href={link} className="font-normal text-xs underline-offset-4 hover:underline">
            {ctx.view.open}
          </Link>
        ) : null}
      </h3>
      {children}
    </section>
  );
}

function Truncated({ value, ctx }: { value: unknown; ctx: Ctx }) {
  return value === true ? <p className="text-warning text-xs">{ctx.view.truncated}</p> : null;
}

function Reconciliation(payload: Json, ctx: Ctx) {
  const v = ctx.view;
  const pairs = list(payload.pairs).map(rec);
  const ambiguous = list(payload.ambiguous).map(rec);
  const unmatched = list(payload.unmatched).map(rec);
  const line = (row: Json) =>
    `${interpolate(v.line, { n: num(row.line_no) })} · ${date(ctx, row.value_date)} · ${money(ctx, row.amount)} · ${str(row.label)}`;
  return (
    <div className="space-y-3">
      <Section title={interpolate(v.pairs, { n: pairs.length })} ctx={ctx}>
        <ul className="space-y-1 text-sm">
          {pairs.map((pair) => (
            <li key={str(pair.line_id)} className="rounded-md border p-2">
              <p>{line(pair)}</p>
              <p className="text-muted-foreground text-xs">
                {v.movement} · {date(ctx, pair.movement_date)} · {str(pair.movement_label)} ·{" "}
                {interpolate(v.daysApart, { n: num(pair.days_apart) })} · {interpolate(v.score, { n: num(pair.score) })}
              </p>
            </li>
          ))}
        </ul>
      </Section>
      {ambiguous.length ? (
        <Section title={interpolate(v.ambiguous, { n: ambiguous.length })} link={href(ctx, "tresorerie")} ctx={ctx}>
          <ul className="space-y-1 text-muted-foreground text-xs">
            {ambiguous.map((row) => (
              <li key={str(row.line_id)}>
                {line(row)} · {interpolate(v.candidates, { n: num(row.candidates) })}
              </li>
            ))}
          </ul>
        </Section>
      ) : null}
      {unmatched.length ? (
        <Section title={interpolate(v.unmatched, { n: unmatched.length })} link={href(ctx, "tresorerie")} ctx={ctx}>
          <ul className="space-y-1 text-muted-foreground text-xs">
            {unmatched.map((row) => (
              <li key={str(row.line_id)}>{line(row)}</li>
            ))}
          </ul>
        </Section>
      ) : null}
      <Truncated value={payload.truncated} ctx={ctx} />
    </div>
  );
}

function Collections(payload: Json, ctx: Ctx) {
  const v = ctx.view;
  const items = list(payload.items).map(rec);
  const first = items[0];
  const buckets = rec(payload.by_bucket);
  return (
    <div className="space-y-3">
      <p className="text-sm">
        {interpolate(v.invoices, {
          n: num(payload.total_count),
          amount: money(ctx, payload.total_outstanding, first ? str(first.currency) : undefined),
        })}
      </p>
      <p className="text-muted-foreground text-xs">
        {Object.entries(v.buckets)
          .map(([code, label]) => `${label} : ${num(buckets[code])}`)
          .join(" · ")}
      </p>
      <ol className="space-y-1 text-sm">
        {items.map((item) => {
          const flags = list(item.flags).map((flag) => key(v.flags, flag));
          const number = item.number === null ? "—" : String(num(item.number));
          return (
            <li key={str(item.document_id)} className="rounded-md border p-2">
              <p className="flex flex-wrap items-baseline justify-between gap-2">
                <Link
                  href={`/dossiers/${ctx.companyId}/ventes/${str(item.document_id)}`}
                  className="underline-offset-4 hover:underline"
                >
                  {num(item.rank)}. {interpolate(v.invoice, { n: number })} · {str(item.partner)}
                </Link>
                <span className="tabular-nums">{money(ctx, item.outstanding_ttc, str(item.currency))}</span>
              </p>
              <p className="text-muted-foreground text-xs">
                {key(v.buckets, item.bucket)} · {interpolate(v.lateDays, { n: num(item.days_late) })} ·{" "}
                {interpolate(v.level, { n: num(item.next_level) })}
                {flags.length ? <span className="text-warning"> · {flags.join(" · ")}</span> : null}
              </p>
            </li>
          );
        })}
      </ol>
      <Truncated value={payload.truncated} ctx={ctx} />
    </div>
  );
}

function anomalies(rows: Json[], ctx: Ctx) {
  const v = ctx.view;
  return (
    <Section title={v.anomalies} ctx={ctx}>
      {rows.length === 0 ? (
        <p className="text-muted-foreground text-xs">{v.noAnomaly}</p>
      ) : (
        <ul className="space-y-1 text-sm">
          {rows.map((row, index) => (
            <li key={`${str(row.code)}-${index}`} className="flex flex-wrap items-baseline gap-2">
              <span>{key(v.anomalyCodes, row.code)}</span>
              {typeof row.account === "string" ? <span className="font-mono text-xs">{row.account}</span> : null}
              {typeof row.count === "number" ? <span className="text-xs">({num(row.count)})</span> : null}
              <Link href={href(ctx, row.source)} className="text-xs underline-offset-4 hover:underline">
                {v.open}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}

function FinanceReport(payload: Json, ctx: Ctx) {
  const v = ctx.view;
  const treasury = rec(payload.treasury);
  const activity = rec(payload.activity);
  const margin = rec(payload.margin_wcr);
  const receivables = rec(payload.receivables);
  const payables = rec(payload.payables);
  const forecast = rec(payload.forecast);
  const variations = rec(payload.variations);
  const since = optStr(variations.since);
  const changes = Object.entries(rec(variations.items)).map(([name, raw]) => [name, rec(raw)] as const);
  const balances = forecast.available === true ? rec(forecast.balances) : null;
  const prudent = forecast.available === true ? rec(forecast.prudent) : null;
  return (
    <div className="space-y-3">
      <p className="text-muted-foreground text-xs">
        {interpolate(v.week, { week: str(payload.week), date: date(ctx, payload.as_of) })}
      </p>
      <div className="grid gap-3 sm:grid-cols-2">
        <Section title={v.treasury} link={href(ctx, treasury.source)} ctx={ctx}>
          <p className="tabular-nums">{money(ctx, treasury.total)}</p>
        </Section>
        <Section title={v.activity} link={href(ctx, activity.source)} ctx={ctx}>
          <p className="text-sm">
            {v.revenueYtd} : <span className="tabular-nums">{money(ctx, activity.revenue_ytd)}</span>
          </p>
          <p className="text-sm">
            {v.resultYtd} : <span className="tabular-nums">{money(ctx, activity.result_ytd)}</span>
          </p>
        </Section>
        <Section title={`${v.margin} · ${v.wcr}`} link={href(ctx, margin.source)} ctx={ctx}>
          {margin.available === true ? (
            <p className="text-sm tabular-nums">
              {money(ctx, margin.commercial_margin)} · {money(ctx, margin.working_capital_need)}
            </p>
          ) : (
            <p className="text-muted-foreground text-xs">{v.unavailable}</p>
          )}
        </Section>
        <Section title={v.receivables} link={href(ctx, receivables.source)} ctx={ctx}>
          <p className="text-sm">
            {v.outstanding} {money(ctx, receivables.outstanding_ttc)} · {v.overdue} {money(ctx, receivables.overdue_ttc)} ·{" "}
            {interpolate(v.dso, { n: num(receivables.dso_days) })}
          </p>
        </Section>
        <Section title={v.payables} link={href(ctx, payables.source)} ctx={ctx}>
          <p className="text-sm">
            {v.outstanding} {money(ctx, payables.outstanding_ttc)} · {v.overdue} {money(ctx, payables.overdue_ttc)} ·{" "}
            {interpolate(v.dpo, { n: num(payables.dpo_days) })}
          </p>
        </Section>
        <Section title={v.forecast} link={href(ctx, forecast.source)} ctx={ctx}>
          {balances && prudent ? (
            <>
              <p className="text-sm">
                {Object.entries(balances)
                  .map(([days, value]) => `${interpolate(v.forecastAt, { n: days })} ${money(ctx, value)}`)
                  .join(" · ")}
              </p>
              <p className="text-muted-foreground text-xs">
                {interpolate(v.lowest, { amount: money(ctx, forecast.lowest), date: date(ctx, forecast.lowest_on) })}
              </p>
              <p className="text-muted-foreground text-xs">
                {interpolate(v.prudentLowest, { amount: money(ctx, prudent.lowest), date: date(ctx, prudent.lowest_on) })}
              </p>
            </>
          ) : (
            <p className="text-muted-foreground text-xs">{v.unavailable}</p>
          )}
        </Section>
      </div>
      {since !== null && changes.length ? (
        <Section title={interpolate(v.variations, { date: date(ctx, since) })} ctx={ctx}>
          <ul className="text-sm">
            {changes.map(([name, change]) => (
              <li key={name} className="tabular-nums">
                {key(v.variationLabels, name)} : {money(ctx, change.previous)} → {money(ctx, change.current)} ({money(ctx, change.delta)})
              </li>
            ))}
          </ul>
        </Section>
      ) : null}
      {anomalies(list(payload.anomalies).map(rec), ctx)}
    </div>
  );
}

function DataQuality(payload: Json, ctx: Ctx) {
  const v = ctx.view;
  const summary = rec(payload.summary);
  const chain = rec(payload.audit_chain);
  const unmapped = rec(payload.unmapped_accounts);
  const reconciliation = rec(payload.reconciliation);
  const review = list(payload.review).map(rec);
  const missing = list(payload.missing_data).map(rec);
  const pending = num(reconciliation.pending_lines);
  const oldest = optStr(reconciliation.oldest_value_date);
  return (
    <div className="space-y-3">
      <p className="text-sm">
        {interpolate(v.summary, {
          important: num(summary.important),
          attention: num(summary.attention),
          info: num(summary.info),
        })}
      </p>
      <Section title={v.reviewTitle} link={href(ctx, "revue")} ctx={ctx}>
        {review.length === 0 ? (
          <p className="text-muted-foreground text-xs">{v.noAnomaly}</p>
        ) : (
          <ul className="space-y-1 text-sm">
            {review.map((finding) => (
              <li key={str(finding.rule)}>
                {key(v.rules, finding.rule)} ({num(finding.count)}) ·{" "}
                <span className="text-muted-foreground text-xs">{key(v.severities, finding.severity)}</span>
              </li>
            ))}
          </ul>
        )}
      </Section>
      <Section title={v.auditTitle} link={href(ctx, chain.source)} ctx={ctx}>
        {chain.ok === true ? (
          <p className="text-sm">{interpolate(v.auditOk, { n: num(chain.events_checked) })}</p>
        ) : (
          <p className="text-destructive text-sm" role="alert">
            {interpolate(v.auditBroken, { seq: num(chain.broken_at_seq), reason: str(chain.reason) })}
          </p>
        )}
      </Section>
      {num(unmapped.count) > 0 ? (
        <Section title={v.anomalyCodes.comptes_non_affectes} link={href(ctx, unmapped.source)} ctx={ctx}>
          <p className="font-mono text-xs">
            {interpolate(v.unmapped, { accounts: list(unmapped.accounts).map(str).join(", ") })}
          </p>
        </Section>
      ) : null}
      {missing.length ? (
        <Section title={v.missing} ctx={ctx}>
          <ul className="space-y-1 text-sm">
            {missing.map((row) => (
              <li key={str(row.code)}>
                {key(v.missingCodes, row.code)} ({num(row.count)}) ·{" "}
                <Link href={href(ctx, row.source)} className="text-xs underline-offset-4 hover:underline">
                  {v.open}
                </Link>
                <span className="block text-muted-foreground text-xs">
                  {list(row.partners)
                    .map((partner) => str(rec(partner).name))
                    .join(", ")}
                </span>
              </li>
            ))}
          </ul>
        </Section>
      ) : null}
      <p className="text-sm">
        {pending > 0 && oldest !== null
          ? interpolate(v.pending, { n: pending, date: date(ctx, oldest) })
          : v.noPendingLines}
      </p>
    </div>
  );
}

const VIEWS: Record<string, (payload: Json, ctx: Ctx) => ReactNode> = {
  rapprochements_releve: Reconciliation,
  relances_a_faire: Collections,
  rapport_daf: FinanceReport,
  controle_qualite: DataQuality,
};

export function Raw({ payload, label }: { payload: Json; label: string }) {
  return (
    <div>
      <p className="mb-1 text-muted-foreground text-xs">{label}</p>
      <pre className="max-h-64 overflow-auto whitespace-pre-wrap break-words rounded-md bg-muted p-3 text-xs">
        {JSON.stringify(payload, null, 2)}
      </pre>
    </div>
  );
}

export function AgentProposalContent({ kind, payload, ...ctx }: ProposalContentProps) {
  const view = VIEWS[kind];
  let node: ReactNode = null;
  if (view) {
    try {
      // Les vues valident tout en étant appelées (pas de composant différé) : une forme
      // inattendue est rattrapée ici, avant que React ne rende quoi que ce soit.
      node = view(payload, ctx);
    } catch (error) {
      if (!(error instanceof Shape) && !(error instanceof RangeError)) throw error;
    }
  }
  return node === null ? <Raw payload={payload} label={ctx.view.raw} /> : node;
}
