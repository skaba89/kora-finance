import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { PlatformMfaNotice } from "@/components/admin/platform-mfa-notice";
import { ReasonForm } from "@/components/commercial/reason-form";
import { UsageTile } from "@/components/commercial/usage-tile";
import { Field, SelectField } from "@/components/forms/field";
import { PageHeader, PageSkeleton } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  attachDossierAction,
  changeScopeEndDateAction,
  changeScopeOfferAction,
  closeScopeAction,
  detachDossierAction,
} from "@/lib/actions/commercial";
import { api, read, readOrForbidden } from "@/lib/api/server";
import { offerLabel, offerValue, SCOPE_STATUSES, scopeActionLabel, scopeEventDetail } from "@/lib/commercial";
import { getCurrentUser } from "@/lib/dal";
import { formatDateTime } from "@/lib/format";
import { getDictionary } from "@/lib/i18n/server";

type Props = PageProps<"/[lang]/administration/abonnements/[scopeId]">;

const PAGE_SIZE = 50;

async function ScopeDetail({ params, searchParams }: Pick<Props, "params" | "searchParams">) {
  const [user, { t, locale }, { scopeId }, query] = await Promise.all([
    getCurrentUser(), getDictionary(), params, searchParams,
  ]);
  if (!user.is_platform_admin) notFound();
  const en = locale === "en";
  const label = (fr: string, english: string) => en ? english : fr;
  const base = `/${locale}/administration/abonnements`;
  const search = typeof query.q === "string" ? query.q.trim().slice(0, 200) : "";
  const offset = typeof query.offset === "string" && /^\d{1,8}$/.test(query.offset) ? Number(query.offset) : 0;
  const path = { scope_id: scopeId };

  const client = await api();
  const detail = await readOrForbidden(client.GET("/api/v1/platform/commercial-scopes/{scope_id}", { params: { path } }));
  if (detail === null) {
    return (
      <main id="main-content" tabIndex={-1}>
        <PageHeader title={label("Abonnement", "Subscription")} />
        <PlatformMfaNotice refused locale={locale} />
      </main>
    );
  }
  const { scope, attached } = detail;
  const open = scope.status !== "closed";
  const [events, offers, candidates] = await Promise.all([
    read(client.GET("/api/v1/platform/commercial-scopes/{scope_id}/events", { params: { path, query: { limit: PAGE_SIZE, offset } } })),
    open ? read(client.GET("/api/v1/platform/commercial-offers")) : [],
    open ? read(client.GET("/api/v1/platform/commercial-scopes/{scope_id}/candidates", { params: { path, query: { q: search } } })) : [],
  ]);
  const otherOffers = offers.filter((offer) => offer.code !== scope.offer_code || offer.version !== scope.offer_version);
  const reasonLabels = { reason: t.archive.reason, reasonHint: t.archive.reasonHint, pending: t.common.pending };

  return (
    <main id="main-content" tabIndex={-1}>
      <PageHeader title={scope.holder_name} subtitle={`${scope.offer_code} v${scope.offer_version} · ${scope.starts_on} → ${scope.ends_on}`} />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Link href={base} className="text-primary text-sm font-medium underline underline-offset-4">
          {label("Tous les abonnements", "All subscriptions")}
        </Link>
        <Badge variant="secondary">{scope.kind === "firm" ? label("Cabinet", "Firm") : label("Entreprise", "Company")}</Badge>
        <Badge variant={scope.status === "active" ? "default" : "outline"}>{SCOPE_STATUSES[scope.status]?.[en ? 1 : 0]}</Badge>
      </div>
      {open && scope.dossiers.exceeded ? (
        <p role="alert" className="border-destructive text-destructive mb-4 rounded-lg border px-4 py-3 text-sm font-medium">
          {label(
            `Dépassement : ${scope.dossiers.used} dossiers actifs pour un plafond de ${scope.dossiers.limit}. Aucune donnée n’est bloquée.`,
            `Over limit: ${scope.dossiers.used} active companies for a limit of ${scope.dossiers.limit}. No data is blocked.`,
          )}
        </p>
      ) : null}
      <section aria-label={label("Consommation", "Usage")} className="mb-6 space-y-2">
        <div className="grid max-w-3xl gap-3 sm:grid-cols-2">
          <UsageTile label={t.usage.dossiers} usage={scope.dossiers} t={t.usage} />
          <UsageTile label={scope.kind === "firm" ? t.usage.firmMembers : t.usage.collaborators} usage={scope.collaborators} t={t.usage}
            hint={label("Indicatif : le contrôle des collaborateurs reste celui de la licence du dossier.", "Informational: collaborators are still controlled by each company license.")} />
        </div>
        <p className="text-muted-foreground text-sm">{t.usage[scope.mode]}</p>
      </section>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="min-w-0">
          <CardHeader><CardTitle>{label("Dossiers rattachés", "Attached companies")} ({attached.length})</CardTitle></CardHeader>
          <CardContent className="space-y-4">
            {attached.length === 0 ? <p className="text-sm">{label("Aucun dossier rattaché.", "No attached company.")}</p> : null}
            <ul className="divide-y">
              {attached.map((dossier) => (
                <li key={dossier.company_id} aria-label={dossier.legal_name} className="space-y-2 py-3">
                  <p className="flex flex-wrap items-center gap-2">
                    <span className="wrap-anywhere font-medium">{dossier.legal_name}</span>
                    {dossier.archived_at ? <Badge variant="outline">{t.archive.badge}</Badge> : null}
                  </p>
                  <p className="text-muted-foreground text-xs">{label("Rattaché le", "Attached on")} {formatDateTime(dossier.attached_at, locale)}</p>
                  {open ? (
                    <details>
                      <summary className="cursor-pointer text-sm underline underline-offset-4">{label("Détacher ce dossier", "Detach this company")}</summary>
                      <div className="mt-2">
                        <ReasonForm action={detachDossierAction.bind(null, scope.id, dossier.company_id)} fieldId={`detacher-${dossier.company_id}`} variant="outline" labels={{
                          ...reasonLabels, submit: label("Détacher", "Detach"),
                          confirm: label("Détacher ce dossier de l’abonnement ? Ses données ne changent pas.", "Detach this company from the subscription? Its data is unchanged."),
                        }} />
                      </div>
                    </details>
                  ) : null}
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>

        {open ? (
          <Card className="min-w-0 self-start">
            <CardHeader><CardTitle>{label("Rattacher un dossier", "Attach a company")}</CardTitle></CardHeader>
            <CardContent className="space-y-4">
              <form method="get" action={`/administration/abonnements/${scope.id}`} className="flex flex-wrap items-end gap-3">
                <Field key={search} id="dossier-recherche" name="q" label={label("Filtrer par nom", "Filter by name")} defaultValue={search} maxLength={200} />
                <Button type="submit" variant="outline">{label("Filtrer", "Filter")}</Button>
              </form>
              {candidates.length === 0 ? (
                <p className="text-sm">{label("Aucun dossier sans abonnement ne correspond.", "No matching company without a subscription.")}</p>
              ) : (
                <ReasonForm action={attachDossierAction.bind(null, scope.id)} fieldId="rattacher" labels={{ ...reasonLabels, submit: label("Rattacher", "Attach") }}>
                  <SelectField key={candidates[0]?.id} name="company_id" label={label("Dossier", "Company")} required options={candidates.map((item) => ({ value: item.id, label: item.name }))} />
                </ReasonForm>
              )}
            </CardContent>
          </Card>
        ) : null}

        {open && otherOffers.length > 0 ? (
          <Card className="min-w-0 self-start">
            <CardHeader><CardTitle>{label("Changer d’offre", "Change plan")}</CardTitle></CardHeader>
            <CardContent className="space-y-3">
              <p className="text-muted-foreground text-sm">{label("Toujours possible, même si la consommation dépasse le nouveau plafond : une alerte est alors affichée et tracée.", "Always possible, even if usage exceeds the new limit: an alert is then displayed and recorded.")}</p>
              <ReasonForm key={offerValue({ code: scope.offer_code, version: scope.offer_version })}
                action={changeScopeOfferAction.bind(null, scope.id, { code: scope.offer_code, version: scope.offer_version })} fieldId="offre"
                labels={{ ...reasonLabels, submit: label("Changer l’offre", "Change plan"), confirm: label("Changer l’offre de cet abonnement ?", "Change the plan of this subscription?") }}>
                <SelectField name="offer" label={label("Nouvelle offre", "New plan")} required options={otherOffers.map((offer) => ({ value: offerValue(offer), label: offerLabel(offer, label) }))} />
              </ReasonForm>
            </CardContent>
          </Card>
        ) : null}

        {open ? (
          <Card className="min-w-0 self-start">
            <CardHeader><CardTitle>{label("Dates et clôture", "Dates and closure")}</CardTitle></CardHeader>
            <CardContent className="space-y-6">
              <ReasonForm key={scope.ends_on} action={changeScopeEndDateAction.bind(null, scope.id)} fieldId="fin" labels={{ ...reasonLabels, submit: label("Modifier la fin", "Change end date") }}>
                <Field name="ends_on" type="date" label={label("Fin (exclue)", "End (exclusive)")} defaultValue={scope.ends_on} required />
              </ReasonForm>
              <details>
                <summary className="cursor-pointer text-sm underline underline-offset-4">{label("Clore l’abonnement", "Close subscription")}</summary>
                <div className="mt-2">
                  <ReasonForm action={closeScopeAction.bind(null, scope.id)} fieldId="cloture" variant="destructive" labels={{
                    ...reasonLabels, submit: label("Clore définitivement", "Close permanently"),
                    confirm: label("Clore cet abonnement et détacher ses dossiers ? Leurs données restent intactes.", "Close this subscription and detach its companies? Their data is untouched."),
                  }} />
                </div>
              </details>
            </CardContent>
          </Card>
        ) : null}
      </div>

      <section aria-labelledby="historique-abonnement" className="mt-8">
        <h2 id="historique-abonnement" className="mb-2 text-lg font-semibold">{label("Historique", "History")} ({events.total})</h2>
        <ol className="divide-y rounded-lg border">
          {events.items.map((event) => {
            const details = scopeEventDetail(event.payload, label);
            return (
              <li key={event.id} className="space-y-1 p-3 text-sm">
                <p className="font-medium">{scopeActionLabel(event.action, label)}{event.company_name ? ` — ${event.company_name}` : ""}</p>
                <p className="text-muted-foreground"><time dateTime={event.occurred_at}>{formatDateTime(event.occurred_at, locale)}</time> · {event.actor_name}</p>
                {event.reason ? <p className="wrap-anywhere">{t.archive.reason} : {event.reason}</p> : null}
                {details ? <p className="wrap-anywhere">{details}</p> : null}
              </li>
            );
          })}
        </ol>
        <nav aria-label={label("Pagination de l’historique", "History pagination")} className="mt-2 flex gap-3 text-sm">
          {offset > 0 ? <Link href={`${base}/${scope.id}?offset=${Math.max(0, offset - PAGE_SIZE)}`}>{label("Plus récents", "Newer")}</Link> : null}
          {offset + PAGE_SIZE < events.total ? <Link href={`${base}/${scope.id}?offset=${offset + PAGE_SIZE}`}>{label("Plus anciens", "Older")}</Link> : null}
        </nav>
      </section>
    </main>
  );
}

export default function ScopePage({ params, searchParams }: Props) {
  return <Suspense fallback={<PageSkeleton />}><ScopeDetail params={params} searchParams={searchParams} /></Suspense>;
}
