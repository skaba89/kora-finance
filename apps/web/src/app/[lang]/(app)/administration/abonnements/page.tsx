import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { PlatformMfaNotice } from "@/components/admin/platform-mfa-notice";
import { ReasonForm } from "@/components/commercial/reason-form";
import { Field, SelectField } from "@/components/forms/field";
import { PageHeader, PageSkeleton } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { openScopeAction } from "@/lib/actions/commercial";
import { api, read, readOrForbidden } from "@/lib/api/server";
import { offerLabel, offerValue, SCOPE_STATUSES } from "@/lib/commercial";
import { getCurrentUser } from "@/lib/dal";
import { getDictionary } from "@/lib/i18n/server";

type Query = PageProps<"/[lang]/administration/abonnements">["searchParams"];

const PAGE_SIZE = 50;

async function ScopeList({ searchParams }: { searchParams: Query }) {
  const [user, { t, locale }, query] = await Promise.all([getCurrentUser(), getDictionary(), searchParams]);
  if (!user.is_platform_admin) notFound();
  const en = locale === "en";
  const label = (fr: string, english: string) => en ? english : fr;
  const title = label("Abonnements et quotas", "Subscriptions and quotas");
  const base = `/${locale}/administration/abonnements`;
  const offset = typeof query.offset === "string" && /^\d{1,8}$/.test(query.offset) ? Number(query.offset) : 0;
  const exceededOnly = query.depassements === "1";
  const kind = query.type === "firm" ? "firm" : "company";
  const search = typeof query.q === "string" ? query.q.trim().slice(0, 200) : "";

  const client = await api();
  const scopes = await readOrForbidden(client.GET("/api/v1/platform/commercial-scopes", {
    params: { query: { limit: PAGE_SIZE, offset, exceeded_only: exceededOnly } },
  }));
  if (scopes === null) {
    return (
      <main id="main-content" tabIndex={-1}>
        <PageHeader title={title} />
        <PlatformMfaNotice refused locale={locale} />
      </main>
    );
  }
  const [offers, holders] = await Promise.all([
    read(client.GET("/api/v1/platform/commercial-offers")),
    search
      ? read(client.GET("/api/v1/platform/commercial-holders", { params: { query: { kind, q: search } } }))
      : [],
  ]);
  const filter = exceededOnly ? "&depassements=1" : "";

  return (
    <main id="main-content" tabIndex={-1}>
      <PageHeader title={title} subtitle={label(
        "Un abonnement couvre un cabinet ou une entreprise ; seuls les dossiers rattachés explicitement sont comptés.",
        "A subscription covers a firm or a company; only explicitly attached companies are counted.",
      )} />
      <Link href={`/${locale}/administration`} className="text-primary mb-4 inline-block text-sm font-medium underline underline-offset-4">
        {label("Retour à l’administration", "Back to administration")}
      </Link>
      <div className="grid gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(280px,1fr)]">
        <section aria-labelledby="liste-abonnements" className="min-w-0 space-y-3">
          <h2 id="liste-abonnements" className="text-lg font-semibold">
            {exceededOnly ? label("Périmètres en dépassement", "Scopes over their limit") : label("Abonnements", "Subscriptions")} ({scopes.total})
          </h2>
          <Link href={exceededOnly ? base : `${base}?depassements=1`} className="text-primary inline-block text-sm underline underline-offset-4">
            {exceededOnly ? label("Afficher tous les abonnements", "Show all subscriptions") : label("Afficher seulement les dépassements", "Show overruns only")}
          </Link>
          {scopes.items.length === 0 ? (
            <p className="rounded-lg border border-dashed p-6 text-sm">
              {exceededOnly ? label("Aucun dépassement.", "No overrun.") : label("Aucun abonnement enregistré.", "No subscription recorded.")}
            </p>
          ) : null}
          <ul className="space-y-3">
            {scopes.items.map((scope) => (
              <li key={scope.id}>
                <Link href={`${base}/${scope.id}`} className="hover:border-primary block rounded-xl border p-4">
                  <span className="flex flex-wrap items-center gap-2">
                    <span className="wrap-anywhere font-semibold">{scope.holder_name}</span>
                    <Badge variant="secondary">{scope.kind === "firm" ? label("Cabinet", "Firm") : label("Entreprise", "Company")}</Badge>
                    <Badge variant={scope.status === "active" ? "default" : "outline"}>{SCOPE_STATUSES[scope.status]?.[en ? 1 : 0]}</Badge>
                    {scope.dossiers.exceeded ? <Badge variant="destructive">{label("Dépassement", "Over limit")}</Badge> : null}
                  </span>
                  <span className="text-muted-foreground mt-1 block text-sm">
                    {scope.offer_code} v{scope.offer_version} · {scope.starts_on} → {scope.ends_on} · {t.usage.dossiers} : {scope.dossiers.used} / {scope.dossiers.limit ?? label("illimité", "unlimited")}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
          <nav aria-label={label("Pagination des abonnements", "Subscription pagination")} className="flex gap-3 text-sm">
            {offset > 0 ? <Link href={`${base}?offset=${Math.max(0, offset - PAGE_SIZE)}${filter}`}>{label("Précédent", "Previous")}</Link> : null}
            {offset + PAGE_SIZE < scopes.total ? <Link href={`${base}?offset=${offset + PAGE_SIZE}${filter}`}>{label("Suivant", "Next")}</Link> : null}
          </nav>
        </section>
        <Card className="self-start">
          <CardHeader><CardTitle>{label("Ouvrir un abonnement", "Open a subscription")}</CardTitle></CardHeader>
          <CardContent className="space-y-6">
            <form method="get" action="/administration/abonnements" className="space-y-3">
              <SelectField key={kind} id="titulaire-type" name="type" label={label("Type de titulaire", "Holder type")} defaultValue={kind} options={[
                { value: "company", label: label("Entreprise", "Company") },
                { value: "firm", label: label("Cabinet", "Firm") },
              ]} />
              <Field key={search} id="titulaire-recherche" name="q" label={label("Nom du titulaire", "Holder name")} defaultValue={search} required maxLength={200} />
              <Button type="submit" variant="outline">{label("Rechercher", "Search")}</Button>
            </form>
            {search && holders.length === 0 ? (
              <p role="status" className="text-sm">{label("Aucun titulaire trouvé.", "No holder found.")}</p>
            ) : null}
            {holders.length > 0 && offers.length === 0 ? (
              <p role="status" className="text-sm">{label("Aucune offre publiée : publiez d’abord une version d’offre.", "No published plan: publish a plan version first.")}</p>
            ) : null}
            {holders.length > 0 && offers.length > 0 ? (
              <ReasonForm key={`${kind}-${search}`} action={openScopeAction.bind(null, kind)} fieldId="ouverture" labels={{
                submit: label("Ouvrir l’abonnement", "Open subscription"),
                confirm: label("Ouvrir cet abonnement ? Aucun paiement n’est enregistré.", "Open this subscription? No payment is recorded."),
                reason: t.archive.reason, reasonHint: t.archive.reasonHint, pending: t.common.pending,
              }}>
                <SelectField name="holder_id" label={label("Titulaire", "Holder")} required options={holders.map((holder) => ({ value: holder.id, label: holder.name }))} />
                <SelectField name="offer" label={label("Offre", "Plan")} required options={offers.map((offer) => ({ value: offerValue(offer), label: offerLabel(offer, label) }))} />
                <Field name="starts_on" type="date" label={label("Début", "Start")} required />
                <Field name="ends_on" type="date" label={label("Fin (exclue)", "End (exclusive)")} required />
              </ReasonForm>
            ) : null}
          </CardContent>
        </Card>
      </div>
    </main>
  );
}

export default function ScopesPage({ searchParams }: PageProps<"/[lang]/administration/abonnements">) {
  return <Suspense fallback={<PageSkeleton />}><ScopeList searchParams={searchParams} /></Suspense>;
}
