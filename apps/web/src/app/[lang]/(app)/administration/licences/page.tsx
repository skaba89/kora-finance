import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { LicenseActivationForm } from "@/components/licenses/license-activation-form";
import { LicenseCreateForm } from "@/components/licenses/license-create-form";
import { OfferPublishForm } from "@/components/licenses/offer-publish-form";
import { LicenseRenewalForm } from "@/components/licenses/license-renewal-form";
import { LicenseSuspensionForm } from "@/components/licenses/license-suspension-form";
import { PlatformMfaNotice } from "@/components/admin/platform-mfa-notice";
import { PageHeader, PageSkeleton } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  activateLicenseAction,
  changeLicenseSuspensionAction,
  createLicenseAction,
  publishOfferAction,
  renewLicenseAction,
} from "@/lib/actions/licenses";
import { api, read, readOrForbidden } from "@/lib/api/server";
import { offerLabel, offerValue } from "@/lib/commercial";
import { nextDay, renewalAvailability } from "@/lib/licenses";
import { getCurrentUser } from "@/lib/dal";
import { formatDate } from "@/lib/format";
import { getDictionary } from "@/lib/i18n/server";
import { MODULE_NAMES, OFFERABLE_MODULES } from "@/lib/module-names";

type Query = PageProps<"/[lang]/administration/licences">["searchParams"];

const statuses: Record<string, [string, string]> = {
  scheduled: ["Programmée", "Scheduled"],
  trial: ["Essai", "Trial"],
  active: ["Active", "Active"],
  suspended: ["Suspendue", "Suspended"],
  expired: ["Expirée", "Expired"],
};

async function LicenseList({ searchParams }: { searchParams: Query }) {
  const [user, { t, locale }, query] = await Promise.all([
    getCurrentUser(), getDictionary(), searchParams,
  ]);
  if (!user.is_platform_admin) notFound();

  const en = locale === "en";
  const label = (fr: string, english: string) => en ? english : fr;
  // Liens internes préfixés par la langue : sans préfixe, le proxy réécrirait
  // avec le cookie de langue et la navigation perdrait la langue affichée.
  const licencesBase = `/${locale}/administration/licences`;
  const offset = typeof query.offset === "string" && /^\d{1,8}$/.test(query.offset)
    ? Number(query.offset) : 0;
  // D2-c : filtre « expire bientôt » appliqué par le serveur sur tous les dossiers.
  const expiringOnly = query.expire === "1";
  const client = await api();
  const companies = await readOrForbidden(client.GET("/api/v1/platform/license-overview", {
    params: { query: { limit: 50, offset, expiring: expiringOnly } },
  }));
  if (companies === null) {
    return (
      <main id="main-content" tabIndex={-1}>
        <PageHeader title={label("Licences commerciales", "Commercial licenses")} />
        <PlatformMfaNotice refused locale={locale} />
      </main>
    );
  }
  // Only accept a company present in the authorized server-side page.
  const selected = typeof query.client === "string"
    ? companies.items.find((item) => item.id === query.client)
    : undefined;
  const today = new Date().toISOString().slice(0, 10);
  const requestedDate = typeof query.as_of === "string" ? query.as_of : undefined;
  // Reject invalid calendar dates rather than silently requesting another period.
  const validDate = requestedDate && /^\d{4}-\d{2}-\d{2}$/.test(requestedDate)
    && !Number.isNaN(Date.parse(`${requestedDate}T00:00:00.000Z`))
    && new Date(`${requestedDate}T00:00:00.000Z`).toISOString().slice(0, 10) === requestedDate;
  const asOf = validDate ? requestedDate : today;
  const requestedStatus = typeof query.status === "string" ? query.status : "";
  const status = requestedStatus && Object.hasOwn(statuses, requestedStatus)
    ? requestedStatus : "";
  const statusSuffix = `${status ? `&status=${status}` : ""}${expiringOnly ? "&expire=1" : ""}`;
  const licenses = selected
    ? await read(client.GET("/api/v1/platform/module-clients/{client_id}/licenses", {
        params: { path: { client_id: selected.id }, query: { as_of: asOf } },
      }))
    : [];
  const offers = await read(client.GET("/api/v1/platform/commercial-offers"));
  const quotaUsage = selected
    ? await read(client.GET("/api/v1/platform/module-clients/{client_id}/quota-usage", {
        params: { path: { client_id: selected.id } },
      }))
    : null;

  const kindLabels: Record<string, string> = {
    paid: label("Payante", "Paid"),
    trial: label("Essai", "Trial"),
  };
  const suspensionLabels = {
    suspend: label("Suspendre", "Suspend"),
    reactivate: label("Réactiver", "Reactivate"),
    reason: label("Motif de l’intervention", "Reason for this change"),
    reasonHint: label(
      "Obligatoire (3 à 500 caractères), conservé dans le journal d’audit.",
      "Required (3 to 500 characters), kept in the audit log.",
    ),
    confirmSuspend: label(
      "Suspendre cette période de licence ? Aucun paiement ni droit comptable n’est modifié.",
      "Suspend this license period? No payment or accounting right is changed.",
    ),
    confirmReactivate: label(
      "Réactiver cette période de licence ?",
      "Reactivate this license period?",
    ),
    pending: t.common.pending,
  };

  const activationLabels = {
    activate: label("Activer", "Activate"),
    reason: label("Motif de l’activation", "Reason for this activation"),
    reasonHint: suspensionLabels.reasonHint,
    confirm: label(
      "Convertir cette période d’essai en période payante ? La conversion est définitive (aucun retour à l’essai) et aucun paiement n’est enregistré.",
      "Convert this trial period into a paid period? The conversion is final (no return to trial) and no payment is recorded.",
    ),
    pending: t.common.pending,
  };
  const activationNoteSuspended = label(
    "Réactiver la période avant de la convertir.",
    "Reactivate the period before converting it.",
  );

  const renewalLabels = (previousEndsOn: string) => ({
    submit: label("Renouveler", "Renew"),
    endsOn: label("Nouvelle fin (exclusive)", "New end (exclusive)"),
    endsOnHint: label(
      `La nouvelle période commence le ${previousEndsOn} ; fin au plus tôt le ${nextDay(previousEndsOn)}.`,
      `The new period starts on ${previousEndsOn}; earliest end ${nextDay(previousEndsOn)}.`,
    ),
    kind: label("Type", "Kind"),
    kinds: { paid: label("Payante", "Paid"), trial: label("Essai", "Trial") },
    reason: label("Motif du renouvellement", "Reason for renewal"),
    reasonHint: suspensionLabels.reasonHint,
    confirm: label(
      "Créer cette nouvelle période ? Aucun paiement n’est enregistré et la période actuelle reste inchangée.",
      "Create this new period? No payment is recorded and the current period is unchanged.",
    ),
    pending: t.common.pending,
  });
  const renewalNotes = {
    suspended: label("Réactiver la période avant de la renouveler.", "Reactivate the period before renewing it."),
    expired: label(
      "Période expirée : pas de renouvellement rétroactif, une nouvelle attribution est nécessaire.",
      "Expired period: no backdated renewal, a new assignment is required.",
    ),
    renewed: label("Déjà renouvelée.", "Already renewed."),
  };

  const publishLabels = {
    submit: label("Publier l’offre", "Publish plan"),
    code: label("Code de l’offre", "Plan code"),
    codeHint: label(
      "Minuscules, chiffres et tirets (ex. pme-pro). Aucun prix n’est enregistré ici.",
      "Lowercase letters, digits and hyphens (e.g. sme-pro). No price is recorded here.",
    ),
    version: label("Version", "Version"),
    modules: label("Modules inclus", "Included modules"),
    modulesHint: label(
      "Cochez aussi les prérequis (la Comptabilité pour la plupart des modules) : l’API refuse une offre incomplète.",
      "Also tick prerequisites (Accounting for most modules): the API rejects an incomplete plan.",
    ),
    activeDossiers: label("Plafond de dossiers actifs", "Active company limit"),
    collaborators: label("Plafond de collaborateurs", "Collaborator limit"),
    limitHint: label("Vide = illimité.", "Empty = unlimited."),
    confirm: label(
      "Publier cette version ? Elle ne pourra plus être modifiée : une correction se publie en version suivante.",
      "Publish this version? It cannot be changed afterwards: publish a new version to correct it.",
    ),
    pending: t.common.pending,
  };
  const createLabels = {
    submit: label("Attribuer", "Assign"),
    offer: label("Version d’offre", "Plan version"),
    noOffer: label(
      "Aucune offre publiée : publiez d’abord une version d’offre.",
      "No published plan: publish a plan version first.",
    ),
    kind: label("Type", "Kind"),
    kinds: { paid: label("Payante", "Paid"), trial: label("Essai", "Trial") },
    startsOn: label("Début (UTC)", "Start (UTC)"),
    endsOn: label("Fin (exclusive)", "End (exclusive)"),
    endsOnHint: label(
      "Le dernier jour couvert est la veille de cette date.",
      "The last covered day is the day before this date.",
    ),
    reason: label("Motif de l’attribution", "Reason for this assignment"),
    reasonHint: suspensionLabels.reasonHint,
    confirm: label(
      "Ouvrir cette période ? Aucun module n’est activé et aucun paiement n’est enregistré.",
      "Open this period? No module is enabled and no payment is recorded.",
    ),
    pending: t.common.pending,
  };
  const offerOptions = offers.map((offer) => ({ value: offerValue(offer), label: offerLabel(offer, label) }));
  const moduleOptions = OFFERABLE_MODULES.map((module) => ({
    value: module, label: MODULE_NAMES[module][en ? 1 : 0],
  }));

  const filteredLicenses = status
    ? licenses.filter((license) => license.status === status)
    : licenses;
  const statusCounts = licenses.reduce<Record<string, number>>((counts, license) => {
    counts[license.status] = (counts[license.status] ?? 0) + 1;
    return counts;
  }, {});

  return (
    <main id="main-content" tabIndex={-1}>
      <PageHeader
        title={label("Licences commerciales", "Commercial licenses")}
        subtitle={label(
          "Offres, attribution et suivi des périodes de licence, audités, sans effet sur les paiements ni les droits comptables.",
          "Plans, assignment and follow-up of license periods, audited, without effect on payments or accounting rights.",
        )}
      />
      <Link href={`/${locale}/administration`} className="text-primary mb-4 inline-block text-sm font-medium underline underline-offset-4">
        {label("Retour à l’administration", "Back to administration")}
      </Link>
      <Card className="mb-4">
        <CardHeader>
          <CardTitle>{label("Offres publiées", "Published plans")} ({offers.length})</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3 text-sm">
          {offers.length === 0
            ? <p>{label("Aucune offre publiée.", "No published plan.")}</p>
            : (
              <ul className="space-y-1">
                {offers.map((offer) => (
                  <li key={offerValue(offer)} className="break-words">
                    {offerLabel(offer, label)} — {offer.modules
                      .map((module) => MODULE_NAMES[module as keyof typeof MODULE_NAMES]?.[en ? 1 : 0] ?? module)
                      .join(", ")}
                  </li>
                ))}
              </ul>
            )}
          <details>
            <summary className="cursor-pointer font-medium">{label("Publier une version d’offre", "Publish a plan version")}</summary>
            <div className="mt-3">
              <OfferPublishForm action={publishOfferAction} modules={moduleOptions} labels={publishLabels} />
            </div>
          </details>
        </CardContent>
      </Card>
      <div className="grid gap-4 lg:grid-cols-[minmax(220px,1fr)_minmax(0,3fr)]">
        <Card>
          <CardHeader>
            <CardTitle>{label("Dossiers clients", "Client companies")} ({companies.total})</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            <nav aria-label={label("Filtre des échéances", "Expiry filter")} className="flex flex-wrap gap-2 text-sm">
              <Link
                href={`${licencesBase}?as_of=${asOf}${status ? `&status=${status}` : ""}`}
                aria-current={expiringOnly ? undefined : "page"}
                className={expiringOnly ? "underline underline-offset-4" : "font-semibold"}
              >
                {label("Tous", "All")}
              </Link>
              <Link
                href={`${licencesBase}?as_of=${asOf}${status ? `&status=${status}` : ""}&expire=1`}
                aria-current={expiringOnly ? "page" : undefined}
                className={expiringOnly ? "font-semibold" : "underline underline-offset-4"}
              >
                {label("Expire bientôt (30 jours)", "Expiring soon (30 days)")}
              </Link>
            </nav>
            {companies.items.length === 0
              ? <p>{expiringOnly
                ? label("Aucune licence n’expire dans les 30 jours.", "No license expires within 30 days.")
                : label("Aucun dossier sur cette page.", "No companies on this page.")}</p>
              : null}
            {companies.items.map((item) => (
              <Link
                key={item.id}
                href={`${licencesBase}?offset=${offset}&client=${item.id}&as_of=${asOf}${statusSuffix}`}
                aria-current={selected?.id === item.id ? "page" : undefined}
                // Nom accessible = raison sociale ; l'échéance est la description du lien.
                aria-label={item.legal_name}
                aria-describedby={`echeance-${item.id}`}
                className={`block break-words rounded-lg border px-3 py-2 text-sm hover:bg-accent ${selected?.id === item.id ? "border-primary font-semibold" : ""}`}
              >
                <span className="block">{item.legal_name}</span>
                <span id={`echeance-${item.id}`} className="text-muted-foreground block text-xs">
                  {item.last_day
                    ? `${label("Fin", "End")} : ${formatDate(item.last_day, locale)} · ${statuses[item.status]?.[en ? 1 : 0] ?? item.status}`
                    : label("Aucune licence", "No license")}
                  {item.expiring ? <Badge variant="outline" className="ml-2">{label("Expire bientôt", "Expiring soon")}</Badge> : null}
                </span>
              </Link>
            ))}
            <nav aria-label={label("Pagination des dossiers", "Company pagination")} className="flex flex-wrap gap-3 text-sm">
              {offset > 0
                ? <Link href={`${licencesBase}?offset=${Math.max(0, offset - 50)}&as_of=${asOf}${statusSuffix}`}>{label("Précédent", "Previous")}</Link>
                : null}
              {offset + 50 < companies.total
                ? <Link href={`${licencesBase}?offset=${offset + 50}&as_of=${asOf}${statusSuffix}`}>{label("Suivant", "Next")}</Link>
                : null}
            </nav>
          </CardContent>
        </Card>
        <section className="min-w-0 space-y-3">
          {!selected ? (
            <p className="text-muted-foreground">
              {label("Sélectionnez un dossier pour consulter ses licences.", "Select a company to view its licenses.")}
            </p>
          ) : (
            <>
              <h2 className="text-lg font-semibold">{selected.legal_name}</h2>
              <form method="get" action="/administration/licences" className="flex flex-wrap items-end gap-3">
                <input type="hidden" name="client" value={selected.id} />
                <input type="hidden" name="offset" value={offset} />
                <label htmlFor="licenses-as-of" className="flex flex-col gap-1 text-sm font-medium">
                  {label("Date de consultation (UTC)", "As-of date (UTC)")}
                  <input id="licenses-as-of" type="date" name="as_of" required
                    defaultValue={asOf} className="border-input bg-background rounded-md border px-3 py-2" />
                </label>
                <label htmlFor="licenses-status" className="flex flex-col gap-1 text-sm font-medium">
                  {label("État", "Status")}
                  <select id="licenses-status" name="status" defaultValue={status}
                    className="border-input bg-background rounded-md border px-3 py-2">
                    <option value="">{label("Tous les états", "All statuses")}</option>
                    {Object.entries(statuses).map(([value, names]) => (
                      <option key={value} value={value}>{names[en ? 1 : 0]}</option>
                    ))}
                  </select>
                </label>
                <button type="submit" className="bg-primary text-primary-foreground rounded-md px-4 py-2 text-sm font-medium">
                  {label("Consulter", "View")}
                </button>
              </form>
              {requestedDate && !validDate
                ? <p role="alert" className="text-destructive text-sm">
                    {label("Date invalide : affichage à la date UTC du jour.", "Invalid date: displaying today’s UTC status.")}
                  </p> : null}
              <p className="text-muted-foreground text-sm">
                {label("États calculés au", "Statuses calculated as of")} <time dateTime={asOf}>{asOf}</time> (UTC)
              </p>
              {quotaUsage ? (
                <section aria-label={label("Quotas commerciaux", "Commercial quotas")} className="space-y-2">
                  <h3 className="text-sm font-semibold">
                    {label("Consommation des quotas", "Quota usage")}
                  </h3>
                  <dl className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    <div className="rounded-lg border p-3">
                      <dt className="text-muted-foreground text-xs">
                        {label("Dossiers actifs", "Active companies")}
                      </dt>
                      <dd className="text-xl font-semibold tabular-nums">
                        {quotaUsage.dossiers.used}
                        {quotaUsage.dossiers.limit === null
                          ? ` ${label("(illimité)", "(unlimited)")}`
                          : ` / ${quotaUsage.dossiers.limit}`}
                      </dd>
                      <dd className="text-muted-foreground text-xs">
                        {quotaUsage.dossiers.remaining === null
                          ? label("Capacité restante illimitée", "Unlimited remaining capacity")
                          : label(
                              `Capacité restante : ${quotaUsage.dossiers.remaining}`,
                              `Remaining capacity: ${quotaUsage.dossiers.remaining}`,
                            )}
                      </dd>
                    </div>
                    <div className="rounded-lg border p-3">
                      <dt className="text-muted-foreground text-xs">
                        {label("Collaborateurs", "Collaborators")}
                      </dt>
                      <dd className="text-xl font-semibold tabular-nums">
                        {quotaUsage.collaborators.used}
                        {quotaUsage.collaborators.limit === null
                          ? ` ${label("(illimité)", "(unlimited)")}`
                          : ` / ${quotaUsage.collaborators.limit}`}
                      </dd>
                      <dd className="text-muted-foreground text-xs">
                        {quotaUsage.collaborators.remaining === null
                          ? label("Capacité restante illimitée", "Unlimited remaining capacity")
                          : label(
                              `Capacité restante : ${quotaUsage.collaborators.remaining}`,
                              `Remaining capacity: ${quotaUsage.collaborators.remaining}`,
                            )}
                      </dd>
                    </div>
                  </dl>
                  <p className="text-muted-foreground text-xs">
                    {label(
                      `Mode ${quotaUsage.mode}${quotaUsage.licensed ? "" : " — aucune licence couvrant aujourd’hui"} ; lecture seule, aucun refus ici.`,
                      `Mode ${quotaUsage.mode}${quotaUsage.licensed ? "" : " — no license covering today"} ; read-only, no refusal here.`,
                    )}
                  </p>
                </section>
              ) : null}
              <section aria-label={label("Répartition des états de licence", "License status distribution")} className="space-y-2">
                <h3 className="text-sm font-semibold">
                  {label("Répartition des périodes du dossier", "Company license periods by status")}
                </h3>
                <dl className="grid grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-5">
                  {Object.entries(statuses).map(([value, names]) => (
                    <div key={value} className="rounded-lg border p-3">
                      <dt className="text-muted-foreground text-xs">{names[en ? 1 : 0]}</dt>
                      <dd className="text-xl font-semibold tabular-nums">{statusCounts[value] ?? 0}</dd>
                    </div>
                  ))}
                </dl>
                <p className="text-muted-foreground text-xs">
                  {label("Comptage des périodes, et non des dossiers, à la date UTC sélectionnée.", "Period counts, not company counts, at the selected UTC date.")}
                </p>
              </section>
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">{label("Nouvelle attribution", "New assignment")}</CardTitle>
                </CardHeader>
                <CardContent>
                  <LicenseCreateForm
                    key={`attribution-${selected.id}`}
                    action={createLicenseAction.bind(null, selected.id)}
                    offers={offerOptions}
                    today={today}
                    labels={createLabels}
                  />
                </CardContent>
              </Card>
              <p className="text-muted-foreground text-sm" role="status">
                {label("Périodes affichées", "Displayed periods")} : {filteredLicenses.length} / {licenses.length}
                {status ? ` — ${statuses[status]?.[en ? 1 : 0]} : ${statusCounts[status] ?? 0}` : ""}
                {" "}({label("dossier sélectionné uniquement", "selected company only")})
              </p>
              {licenses.length === 0
                ? <p>{label("Aucune période de licence enregistrée.", "No license periods recorded.")}</p>
                : filteredLicenses.length === 0
                  ? <p>{label("Aucune période pour cet état.", "No periods match this status.")}</p>
                  : null}
              <div className="grid gap-3 xl:grid-cols-2">
                {filteredLicenses.map((license) => (
                  <Card key={license.id}>
                    <CardHeader className="space-y-2">
                      <CardTitle className="break-words text-base">
                        {license.offer_code} — v{license.offer_version}
                      </CardTitle>
                      <div>
                        <Badge variant={license.status === "active" ? "default" : "secondary"}>
                          {statuses[license.status]?.[en ? 1 : 0] ?? license.status}
                        </Badge>
                      </div>
                    </CardHeader>
                    <CardContent className="space-y-2 text-sm">
                      <p>{label("Type", "Kind")} : {kindLabels[license.kind] ?? license.kind}</p>
                      <p>{label("Début", "Start")} : <time dateTime={license.starts_on}>{license.starts_on}</time></p>
                      <p>{label("Fin", "End")} : <time dateTime={license.ends_on}>{license.ends_on}</time></p>
                      {license.suspended
                        ? <p>{label("Suspension enregistrée", "Suspension recorded")}</p>
                        : null}
                      <LicenseSuspensionForm
                        key={`${license.id}-${license.suspended}`}
                        action={changeLicenseSuspensionAction.bind(
                          null, selected.id, license.id, license.suspended,
                        )}
                        suspended={license.suspended}
                        labels={suspensionLabels}
                        fieldId={license.id}
                      />
                      {license.kind === "trial"
                        ? license.suspended
                          ? <p className="text-muted-foreground text-xs">{activationNoteSuspended}</p>
                          : (
                            <LicenseActivationForm
                              key={`activation-${license.id}`}
                              action={activateLicenseAction.bind(null, selected.id, license.id)}
                              labels={activationLabels}
                              fieldId={license.id}
                            />
                          )
                        : null}
                      {(() => {
                        const availability = renewalAvailability(license, licenses, today);
                        return availability === "available" ? (
                          <LicenseRenewalForm
                            key={`renouvellement-${license.id}`}
                            action={renewLicenseAction.bind(null, selected.id, license.id)}
                            previousEndsOn={license.ends_on}
                            labels={renewalLabels(license.ends_on)}
                            fieldId={license.id}
                          />
                        ) : (
                          <p className="text-muted-foreground text-xs">{renewalNotes[availability]}</p>
                        );
                      })()}
                    </CardContent>
                  </Card>
                ))}
              </div>
            </>
          )}
        </section>
      </div>
    </main>
  );
}

export default function LicensesPage({ searchParams }: PageProps<"/[lang]/administration/licences">) {
  return <Suspense fallback={<PageSkeleton />}><LicenseList searchParams={searchParams} /></Suspense>;
}
