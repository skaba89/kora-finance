import type { Metadata } from "next";
import Link from "next/link";
import { ArrowLeftRight, CheckCircle2, Clock, ListChecks, Wallet } from "lucide-react";

import { DataTable } from "@/components/data-table";
import { KpiCard } from "@/components/kpi-card";
import { ActionForm } from "@/components/forms/action-form";
import { InlineAction } from "@/components/forms/inline-action";
import { Field, SelectField } from "@/components/forms/field";
import { PageHeader } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { ReadingAutoRefresh } from "@/components/attachments/reading-auto-refresh";
import { CounterpartField } from "@/components/treasury/counterpart-field";
import { PageNav } from "@/components/treasury/page-nav";
import { StatementUploadForm } from "@/components/treasury/statement-upload-form";
import {
  applyStatementCategoryAction,
  createTreasuryAccountAction,
  deleteStatementAction,
  ignoreStatementLineAction,
  importStatementAction,
  matchStatementLineAction,
  recordTreasuryMovementAction,
  recordTreasuryTransferAction,
  requestStatementCategorizationAction,
  restoreStatementLineAction,
  unmatchStatementLineAction,
} from "@/lib/actions/treasury";
import { api } from "@/lib/api/server";
import {
  can,
  getActiveAccounts,
  getAiEngine,
  getCompany,
  getModuleCapabilities,
  getMatchCandidates,
  getReconciliationOverview,
  getStatementLines,
  getTreasuryAccounts,
  getTreasuryMovements,
  getTreasuryStatements,
} from "@/lib/dal";
import { formatMoney } from "@/lib/format";
import { interpolate } from "@/lib/i18n/interpolate";
import { getDictionary } from "@/lib/i18n/server";
import { pageOffset, TREASURY_PAGE_SIZE, treasuryHref, treasuryView } from "@/lib/treasury-pages";

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getDictionary();
  return { title: t.treasury.title };
}

const KINDS = ["BANQUE", "CAISSE", "MOBILE_MONEY"] as const;
const MOVEMENTS = ["DEPOT", "RETRAIT", "FRAIS"] as const;
const OPERATORS = ["ORANGE_MONEY_GN", "MTN_MOMO_GN"] as const;

/** Page trésorerie : comptes financiers, mouvements et virements internes (3A),
 * relevés bancaires importés (3B), rapprochement assisté (3C). */
export default async function TreasuryPage({
  params,
  searchParams,
}: PageProps<"/[lang]/dossiers/[companyId]/tresorerie">) {
  const { companyId } = await params;
  const view = treasuryView(await searchParams);
  const { compte: compteParam, releve: releveParam, ligne: ligneParam } = view;
  const [{ t, locale }, company, accountList, glAccounts, capabilities, engine] = await Promise.all([
    getDictionary(),
    getCompany(companyId),
    getTreasuryAccounts(companyId),
    getActiveAccounts(companyId),
    getModuleCapabilities(companyId),
    getAiEngine(),
  ]);
  const engineName = t.aiEngine[engine];
  const accounts = accountList.items;
  const manage = can(company, "treasury:manage");
  const canCreate = manage && capabilities.some(row => row.module === "treasury" && row.configured_status === "enabled");
  const selectedId = compteParam ?? accounts[0]?.id;
  const selected = accounts.find((account) => account.id === selectedId);
  const movements = selected ? await getTreasuryMovements(companyId, selected.id, pageOffset(view.mouvements)) : null;
  // Les relevés sont visibles dès la lecture (treasury:read) ; import et tri exigent treasury:manage.
  const statements = selected ? await getTreasuryStatements(companyId, selected.id, pageOffset(view.releves)) : null;
  const selectedStatement =
    statements && releveParam ? statements.items.find((item) => item.id === releveParam) : null;
  const statementLines = selectedStatement
    ? await getStatementLines(companyId, selectedStatement.id, pageOffset(view.lignes))
    : null;
  // Rapprochement (3C) : vue d'ensemble du compte, et candidats de la ligne choisie.
  // Lecture pour tout le monde (proposer n'écrit rien) ; confirmer exige treasury:manage.
  const overview = selected ? await getReconciliationOverview(companyId, selected.id) : null;
  const selectedLine = statementLines?.items.find((line) => line.id === ligneParam) ?? null;
  const candidates =
    selectedStatement && selectedLine && selectedLine.status === "PENDING"
      ? await getMatchCandidates(companyId, selectedStatement.id, selectedLine.id)
      : null;
  const treasuryGl = glAccounts.filter((account) => /^(52|57)/.test(account.number));
  // Catégorisation par l'assistant IA (7C) : visible seulement si le module est actif.
  const aiEnabled = capabilities.some((row) => row.module === "ai" && row.configured_status === "enabled");
  const categorization = selectedStatement && aiEnabled
    ? (await (await api()).GET(
        "/api/v1/companies/{company_id}/treasury/statements/{statement_id}/ai-categorization",
        { params: { path: { company_id: companyId, statement_id: selectedStatement.id } } },
      )).data ?? null
    : null;
  const aiByLine = new Map((categorization?.lines ?? []).map((proposal) => [proposal.line_id, proposal]));

  return (
    <>
      <PageHeader title={t.treasury.title} subtitle={t.treasury.subtitle} />
      <p className="text-muted-foreground -mt-4 mb-4 text-xs">{t.treasury.immutableNotice}</p>

      {accounts.length === 0 ? (
        <p className="text-muted-foreground mb-6">{t.treasury.empty}</p>
      ) : (
        <DataTable label={t.treasury.title}>
          <TableHeader>
            <TableRow>
              <TableHead>{t.treasury.name}</TableHead>
              <TableHead className="hidden sm:table-cell">{t.treasury.movementKind}</TableHead>
              <TableHead className="hidden md:table-cell">{t.treasury.glAccount}</TableHead>
              <TableHead className="text-right">{t.treasury.balance}</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {accounts.map((account) => (
              <TableRow key={account.id} className={`${account.is_active ? "" : "opacity-60"} ${account.id === selected?.id ? "bg-primary/5" : ""}`}>
                <TableCell className="whitespace-normal">
                  <Link
                    href={`?compte=${account.id}`}
                    aria-current={account.id === selected?.id ? "page" : undefined}
                    className="font-medium text-primary underline-offset-4 hover:underline"
                  >
                    {account.name}
                  </Link>
                  {account.account_number_masked ? (
                    <span className="text-muted-foreground ml-2 font-mono text-xs">
                      {account.account_number_masked}
                    </span>
                  ) : null}
                  {!account.is_active ? (
                    <Badge variant="outline" className="ml-2">
                      {t.treasury.inactive}
                    </Badge>
                  ) : null}
                </TableCell>
                <TableCell className="hidden sm:table-cell">
                  {t.treasury.kinds[account.kind]}
                  {account.operator ? (
                    <span className="text-muted-foreground block text-xs">
                      {(t.treasury.operators as Record<string, string>)[account.operator] ??
                        account.operator}
                    </span>
                  ) : null}
                </TableCell>
                <TableCell className="hidden font-mono text-xs md:table-cell">
                  {account.gl_account_number}
                </TableCell>
                <TableCell className="text-right font-semibold tabular-nums">
                  {formatMoney(BigInt(account.balance), "GNF", locale)}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </DataTable>
      )}

      {selected && movements ? (
        <Card className="mt-8">
          <CardHeader>
            <CardTitle className="text-base">
              {t.treasury.movements} — {selected.name}
            </CardTitle>
          </CardHeader>
          <CardContent>
            {movements.total === 0 ? (
              <p className="text-muted-foreground">{t.treasury.noMovement}</p>
            ) : (
              <>
              <DataTable label={t.treasury.movements}>
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-28">{t.treasury.movementDate}</TableHead>
                    <TableHead>{t.treasury.movementKind}</TableHead>
                    <TableHead className="hidden sm:table-cell">{t.treasury.label}</TableHead>
                    <TableHead className="hidden md:table-cell">{t.treasury.counterpart}</TableHead>
                    <TableHead className="text-right">{t.treasury.amount}</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {movements.items.map((movement) => (
                    <TableRow key={movement.id}>
                      <TableCell>{movement.movement_date}</TableCell>
                      <TableCell>
                        {t.treasury.movementKinds[movement.kind]}
                        <span className="text-muted-foreground block text-xs">
                          {t.treasury.direction[movement.direction]}
                        </span>
                        <span className="block whitespace-normal text-xs sm:hidden">{movement.label}</span>
                      </TableCell>
                      <TableCell className="hidden whitespace-normal sm:table-cell">
                        <span>{movement.label}</span>
                        {movement.entry_number ? (
                          <span className="text-muted-foreground block font-mono text-xs">
                            {t.treasury.entryNumber} n°{movement.entry_number}
                          </span>
                        ) : null}
                      </TableCell>
                      <TableCell className="hidden font-mono text-xs md:table-cell">
                        {movement.counterpart_number}
                      </TableCell>
                      <TableCell className="text-right tabular-nums">
                        {formatMoney(BigInt(movement.amount), "GNF", locale)}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </DataTable>
              <PageNav
                label={t.treasury.pages.movements}
                total={movements.total}
                offset={pageOffset(view.mouvements)}
                count={movements.items.length}
                size={TREASURY_PAGE_SIZE}
                previousHref={treasuryHref(view, { mouvements: view.mouvements - 1, ligne: undefined })}
                nextHref={treasuryHref(view, { mouvements: view.mouvements + 1, ligne: undefined })}
                text={t.common}
              />
              </>
            )}
          </CardContent>
        </Card>
      ) : null}

      {selected && statements ? (
        <Card className="mt-8" role="region" aria-labelledby="statements-title">
          <CardHeader>
            <CardTitle id="statements-title" className="text-base">
              {t.treasury.releves.title} — {selected.name}
            </CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <p className="text-muted-foreground text-sm">{t.treasury.releves.subtitle}</p>
            {overview ? (
              <div className="grid grid-cols-2 gap-3 xl:grid-cols-3 2xl:grid-cols-5">
                <KpiCard label={t.treasury.rapprochement.overview.pending} value={String(overview.lines_pending)} icon={Clock} primary />
                <KpiCard label={t.treasury.rapprochement.overview.matched} value={String(overview.lines_matched)} icon={CheckCircle2} />
                <KpiCard label={t.treasury.rapprochement.overview.ignored} value={String(overview.lines_ignored)} icon={ListChecks} />
                <KpiCard label={t.treasury.rapprochement.overview.pendingNet} value={formatMoney(BigInt(overview.pending_net), "GNF", locale)} icon={Wallet} />
                <KpiCard label={t.treasury.rapprochement.overview.movements} value={String(overview.movements_unmatched)} icon={ArrowLeftRight} />
              </div>
            ) : null}
            {selectedStatement && statementLines ? (
              <>
                <p className="text-sm">
                  <Link
                    href={treasuryHref(view, { releve: undefined, ligne: undefined, lignes: 1 })}
                    className="underline underline-offset-4"
                  >
                    {t.treasury.releves.backToList}
                  </Link>
                  <span className="text-muted-foreground ml-2 font-mono text-xs">
                    {selectedStatement.filename} ·{" "}
                    {selectedStatement.line_count} {t.treasury.releves.linesCount.toLowerCase()}
                  </span>
                </p>
                {aiEnabled ? (
                  <section className="bg-muted/30 space-y-2 rounded-md border p-3 text-sm" aria-labelledby="ai-categorization-title">
                    <p id="ai-categorization-title" className="font-medium">{t.treasury.ai.title}</p>
                    <p className="text-muted-foreground text-xs">{interpolate(t.treasury.ai.notice, { engine: engineName })} {t.treasury.ai.expert}</p>
                    {categorization?.status === "pending" ? (
                      <p role="status">
                        {t.treasury.ai.pending}
                        <ReadingAutoRefresh />
                      </p>
                    ) : null}
                    {categorization?.status === "failed" ? (
                      <p role="status">{interpolate(t.treasury.ai.failed, { code: categorization.error_code ?? "" })}</p>
                    ) : null}
                    {categorization?.status === "succeeded" ? (
                      <p className="text-muted-foreground text-xs">{t.treasury.ai.otherAccount}</p>
                    ) : null}
                    {manage && (!categorization || categorization.status === "failed") ? (
                      <InlineAction
                        action={requestStatementCategorizationAction.bind(null, companyId, selectedStatement.id)}
                        label={categorization ? t.treasury.ai.retry : t.treasury.ai.request}
                        pendingLabel={t.common.pending}
                        confirm={interpolate(t.treasury.ai.confirmRequest, { engine: engineName })}
                        showSuccess
                      />
                    ) : null}
                  </section>
                ) : null}
                <DataTable label={selectedStatement.filename}>
                  <TableHeader>
                    <TableRow>
                      <TableHead className="w-12">{t.treasury.releves.lineNo}</TableHead>
                      <TableHead className="w-28">{t.treasury.releves.lineDate}</TableHead>
                      <TableHead>{t.treasury.releves.lineLabel}</TableHead>
                      <TableHead className="hidden md:table-cell">{t.treasury.releves.lineRef}</TableHead>
                      <TableHead className="text-right">{t.treasury.releves.lineAmount}</TableHead>
                      <TableHead className="w-32">{t.treasury.releves.lineStatus}</TableHead>
                      {manage ? <TableHead className="w-28" /> : null}
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {statementLines.items.map((line) => (
                      <TableRow key={line.id} className={line.status === "IGNORED" ? "opacity-60" : undefined}>
                        <TableCell className="font-mono text-xs">{line.line_no}</TableCell>
                        <TableCell>{line.value_date}</TableCell>
                        <TableCell className="whitespace-normal">
                          {line.label}
                          {line.duplicate ? (
                            <Badge variant="outline" className="ml-2">
                              {t.treasury.releves.duplicate}
                            </Badge>
                          ) : null}
                          {(() => {
                            const proposal = line.status === "PENDING" ? aiByLine.get(line.id) : undefined;
                            if (!proposal || proposal.applied_movement_id) return null;
                            const account = proposal.account_number
                              ? `${proposal.account_number} — ${proposal.account_label ?? ""}`
                              : null;
                            return (
                              <div className="mt-1 space-y-1 text-xs">
                                <p className="text-muted-foreground">
                                  {account ? interpolate(t.treasury.ai.proposed, { account }) : t.treasury.ai.none}
                                  {proposal.reason ? ` · ${proposal.reason}` : ""}
                                </p>
                                {proposal.checks.length > 0 ? (
                                  <ul className="list-disc pl-4 text-amber-800 dark:text-amber-300">
                                    {proposal.checks.map((check) => <li key={check.code}>{check.message}</li>)}
                                  </ul>
                                ) : null}
                                {manage && proposal.account_id && account ? (
                                  <InlineAction
                                    action={applyStatementCategoryAction.bind(
                                      null,
                                      companyId,
                                      selectedStatement.id,
                                      line.id,
                                      proposal.account_id,
                                    )}
                                    label={t.treasury.ai.apply}
                                    pendingLabel={t.common.pending}
                                    variant="secondary"
                                    confirm={interpolate(t.treasury.ai.confirmApply, { account })}
                                    showSuccess
                                  />
                                ) : null}
                              </div>
                            );
                          })()}
                        </TableCell>
                        <TableCell className="hidden font-mono text-xs md:table-cell">
                          {line.reference}
                        </TableCell>
                        <TableCell className="text-right tabular-nums">
                          {formatMoney(BigInt(line.amount), "GNF", locale)}
                        </TableCell>
                        <TableCell>
                          <Badge
                            variant={
                              line.status === "IGNORED"
                                ? "outline"
                                : line.status === "MATCHED"
                                  ? "secondary"
                                  : "default"
                            }
                          >
                            {t.treasury.releves.statuses[line.status]}
                          </Badge>
                        </TableCell>
                        {manage ? (
                          <TableCell>
                            {line.status === "MATCHED" ? (
                              <InlineAction
                                action={unmatchStatementLineAction.bind(
                                  null,
                                  companyId,
                                  selectedStatement.id,
                                  line.id,
                                )}
                                label={t.treasury.rapprochement.unmatch}
                                pendingLabel={t.common.pending}
                                variant="ghost"
                                confirm={t.treasury.rapprochement.unmatchConfirm}
                              />
                            ) : (
                              <div className="flex flex-wrap items-center gap-3">
                                {line.status === "PENDING" ? (
                                  <Link
                                    href={treasuryHref(view, { ligne: line.id })}
                                    className="text-sm underline underline-offset-4"
                                  >
                                    {t.treasury.rapprochement.propose}
                                  </Link>
                                ) : null}
                                <InlineAction
                                  action={
                                    line.status === "IGNORED"
                                      ? restoreStatementLineAction.bind(
                                          null,
                                          companyId,
                                          selectedStatement.id,
                                          line.id,
                                        )
                                      : ignoreStatementLineAction.bind(
                                          null,
                                          companyId,
                                          selectedStatement.id,
                                          line.id,
                                        )
                                  }
                                  label={
                                    line.status === "IGNORED"
                                      ? t.treasury.releves.restore
                                      : t.treasury.releves.ignore
                                  }
                                  pendingLabel={t.common.pending}
                                  variant="ghost"
                                />
                              </div>
                            )}
                          </TableCell>
                        ) : null}
                      </TableRow>
                    ))}
                  </TableBody>
                </DataTable>
                <PageNav
                  label={t.treasury.pages.lines}
                  total={statementLines.total}
                  offset={pageOffset(view.lignes)}
                  count={statementLines.items.length}
                  size={TREASURY_PAGE_SIZE}
                  previousHref={treasuryHref(view, { lignes: view.lignes - 1, ligne: undefined })}
                  nextHref={treasuryHref(view, { lignes: view.lignes + 1, ligne: undefined })}
                  text={t.common}
                />

                {candidates ? (
                  <div
                    className="min-w-0 space-y-3 rounded-xl border p-4"
                    role="region"
                    aria-labelledby="candidates-title"
                  >
                    <p className="text-sm font-medium" id="candidates-title">
                      {interpolate(t.treasury.rapprochement.candidatesTitle, {
                        line: selectedLine?.line_no ?? "",
                      })}
                    </p>
                    <p className="text-muted-foreground mt-1 text-xs">
                      {selectedLine?.value_date} · {formatMoney(BigInt(selectedLine?.amount ?? 0), "GNF", locale)} ·{" "}
                      {selectedLine?.label}
                    </p>
                    <p className="text-muted-foreground mt-2 text-xs">
                      {t.treasury.rapprochement.confirmNotice}
                    </p>
                    {candidates.candidates.length === 0 ? (
                      <p className="text-muted-foreground mt-3 text-sm">
                        {t.treasury.rapprochement.noCandidates}
                      </p>
                    ) : (
                      <DataTable label={t.treasury.rapprochement.propose}>
                        <TableHeader>
                          <TableRow>
                            <TableHead className="w-28">{t.treasury.movementDate}</TableHead>
                            <TableHead>{t.treasury.movementKind}</TableHead>
                            <TableHead>{t.treasury.label}</TableHead>
                            <TableHead className="text-right">{t.treasury.amount}</TableHead>
                            <TableHead className="hidden w-24 sm:table-cell">
                              {t.treasury.rapprochement.daysApart.replace("{days}", "").trim()}
                            </TableHead>
                            {manage ? <TableHead className="w-28" /> : null}
                          </TableRow>
                        </TableHeader>
                        <TableBody>
                          {candidates.candidates.map((candidate) => (
                            <TableRow key={candidate.id}>
                              <TableCell>{candidate.movement_date}</TableCell>
                              <TableCell>
                                {t.treasury.movementKinds[candidate.kind]}
                                <span className="text-muted-foreground block text-xs">
                                  {t.treasury.direction[candidate.direction]}
                                </span>
                              </TableCell>
                              <TableCell className="whitespace-normal">
                                {candidate.label}
                                {candidate.entry_number ? (
                                  <span className="text-muted-foreground block font-mono text-xs">
                                    {interpolate(t.treasury.rapprochement.entryNumber, {
                                      number: candidate.entry_number,
                                    })}
                                  </span>
                                ) : null}
                              </TableCell>
                              <TableCell className="text-right tabular-nums">
                                {formatMoney(BigInt(candidate.amount), "GNF", locale)}
                              </TableCell>
                              <TableCell className="hidden font-mono text-xs sm:table-cell">
                                {candidate.days_apart}
                              </TableCell>
                              {manage ? (
                                <TableCell>
                                  <InlineAction
                                    action={matchStatementLineAction.bind(
                                      null,
                                      companyId,
                                      selectedStatement.id,
                                      selectedLine?.id ?? "",
                                      candidate.id,
                                    )}
                                    label={t.treasury.rapprochement.confirm}
                                    pendingLabel={t.common.pending}
                                    variant="secondary"
                                  />
                                </TableCell>
                              ) : null}
                            </TableRow>
                          ))}
                        </TableBody>
                      </DataTable>
                    )}
                    <p className="mt-3">
                      <Link
                        href={treasuryHref(view, { ligne: undefined })}
                        className="text-sm underline underline-offset-4"
                      >
                        {t.treasury.rapprochement.backToLines}
                      </Link>
                    </p>
                  </div>
                ) : null}
              </>
            ) : statements.total === 0 ? (
              <p className="text-muted-foreground">{t.treasury.releves.noStatement}</p>
            ) : (
              <>
              <DataTable label={t.treasury.releves.title}>
                <TableHeader>
                  <TableRow>
                    <TableHead>{t.treasury.releves.filename}</TableHead>
                    <TableHead className="w-20">{t.treasury.releves.format}</TableHead>
                    <TableHead className="hidden sm:table-cell">{t.treasury.releves.period}</TableHead>
                    <TableHead className="text-right">{t.treasury.releves.linesCount}</TableHead>
                    <TableHead className="w-40" />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {statements.items.map((statement) => (
                    <TableRow key={statement.id}>
                      <TableCell className="break-all font-medium">{statement.filename}</TableCell>
                      <TableCell>
                        <Badge variant="outline">{statement.format}</Badge>
                      </TableCell>
                      <TableCell className="hidden text-sm sm:table-cell">
                        {statement.period_start} → {statement.period_end}
                      </TableCell>
                      <TableCell className="text-right tabular-nums">{statement.line_count}</TableCell>
                      <TableCell>
                        <div className="flex flex-wrap items-center gap-3">
                          <Link
                            href={treasuryHref(view, { releve: statement.id, ligne: undefined, lignes: 1 })}
                            className="text-sm underline underline-offset-4"
                          >
                            {t.treasury.releves.viewLines}
                          </Link>
                          {manage ? <InlineAction
                            action={deleteStatementAction.bind(null, companyId, statement.id)}
                            label={t.treasury.releves.delete}
                            pendingLabel={t.common.pending}
                            variant="destructive"
                            confirm={t.treasury.releves.deleteConfirm}
                          /> : null}
                        </div>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </DataTable>
              <PageNav
                label={t.treasury.pages.statements}
                total={statements.total}
                offset={pageOffset(view.releves)}
                count={statements.items.length}
                size={TREASURY_PAGE_SIZE}
                previousHref={treasuryHref(view, { releves: view.releves - 1, ligne: undefined })}
                nextHref={treasuryHref(view, { releves: view.releves + 1, ligne: undefined })}
                text={t.common}
              />
              </>
            )}
          </CardContent>
        </Card>
      ) : null}

      {canCreate ? (
        <div className="mt-8 grid gap-8 lg:grid-cols-2">
          <Card className="max-w-xl">
            <CardHeader>
              <CardTitle className="text-base">{t.treasury.addTitle}</CardTitle>
            </CardHeader>
            <CardContent>
              <ActionForm
                action={createTreasuryAccountAction.bind(null, companyId)}
                submitLabel={t.common.create}
                pendingLabel={t.common.pending}
                resetOnSuccess
              >
                <Field label={t.treasury.name} name="name" required maxLength={120} />
                <SelectField
                  label={t.treasury.movementKind}
                  name="kind"
                  required
                  options={KINDS.map((kind) => ({ value: kind, label: t.treasury.kinds[kind] }))}
                />
                <SelectField
                  label={t.treasury.operator}
                  name="operator"
                  options={[
                    { value: "", label: "—" },
                    ...OPERATORS.map((operator) => ({
                      value: operator,
                      label: (t.treasury.operators as Record<string, string>)[operator] ?? operator,
                    })),
                  ]}
                />
                <SelectField
                  label={t.treasury.glAccount}
                  name="gl_account_id"
                  required
                  hint={t.treasury.glAccountHint}
                  options={treasuryGl.map((account) => ({
                    value: account.id,
                    label: `${account.number} — ${account.label}`,
                  }))}
                />
                <Field
                  label={t.treasury.maskedNumber}
                  name="account_number_masked"
                  maxLength={40}
                  hint={t.treasury.maskedNumberHint}
                />
              </ActionForm>
            </CardContent>
          </Card>

          <Card className="max-w-xl">
            <CardHeader>
              <CardTitle className="text-base">{t.treasury.addMovementTitle}</CardTitle>
            </CardHeader>
            <CardContent>
              {accounts.length === 0 ? null : (
                <ActionForm
                  action={recordTreasuryMovementAction.bind(null, companyId, selectedId ?? "")}
                  submitLabel={t.treasury.movement}
                  pendingLabel={t.common.pending}
                  resetOnSuccess
                >
                  <SelectField
                    label={t.treasury.movementKind}
                    id="treasury-movement-kind"
                    name="kind"
                    required
                    options={MOVEMENTS.map((kind) => ({
                      value: kind,
                      label: t.treasury.movementKinds[kind],
                    }))}
                  />
                  <Field
                    label={t.treasury.amount}
                    id="treasury-movement-amount"
                    name="amount"
                    type="number"
                    required
                    min="1"
                    step="1"
                  />
                  <Field id="treasury-movement-date" label={t.treasury.movementDate} name="movement_date" type="date" required />
                  <CounterpartField
                    companyId={companyId}
                    locale={locale}
                    accounts={glAccounts.map((account) => ({
                      value: account.id,
                      label: `${account.number} — ${account.label}`,
                    }))}
                    labels={{
                      label: t.treasury.label,
                      counterpart: t.treasury.counterpart,
                      counterpartHint: t.treasury.counterpartHint,
                      ...t.treasury.suggestions,
                    }}
                  />
                  <Field id="treasury-movement-reference" label={t.treasury.reference} name="reference" maxLength={60} />
                </ActionForm>
              )}
            </CardContent>
          </Card>

          <Card className="max-w-xl">
            <CardHeader>
              <CardTitle className="text-base">{t.treasury.transferTitle}</CardTitle>
            </CardHeader>
            <CardContent>
              {accounts.length >= 2 ? (
                <ActionForm
                  action={recordTreasuryTransferAction.bind(null, companyId)}
                  submitLabel={t.treasury.transferTitle}
                  pendingLabel={t.common.pending}
                  resetOnSuccess
                >
                  <SelectField
                    label={t.treasury.source}
                    name="source_account_id"
                    required
                    options={accounts
                      .filter((account) => account.is_active)
                      .map((account) => ({ value: account.id, label: account.name }))}
                  />
                  <SelectField
                    label={t.treasury.target}
                    name="target_account_id"
                    required
                    options={accounts
                      .filter((account) => account.is_active)
                      .map((account) => ({ value: account.id, label: account.name }))}
                  />
                  <Field
                    label={t.treasury.amount}
                    name="amount"
                    type="number"
                    required
                    min="1"
                    step="1"
                  />
                  <Field label={t.treasury.movementDate} name="movement_date" type="date" required />
                  <Field label={t.treasury.label} name="label" required maxLength={200} />
                  <Field label={t.treasury.reference} name="reference" maxLength={60} />
                </ActionForm>
              ) : null}
            </CardContent>
          </Card>

          {selected ? (
            <Card className="max-w-xl">
              <CardHeader>
                <CardTitle className="text-base">{t.treasury.releves.importTitle}</CardTitle>
              </CardHeader>
              <CardContent>
                <StatementUploadForm
                  action={importStatementAction.bind(null, companyId, selected.id)}
                  labels={{
                    file: t.treasury.releves.file,
                    hint: t.treasury.releves.fileHint,
                    submit: t.treasury.releves.import,
                    pending: t.treasury.releves.importing,
                  }}
                />
              </CardContent>
            </Card>
          ) : null}
        </div>
      ) : null}
    </>
  );
}
