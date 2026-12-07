import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { PlatformMfaNotice } from "@/components/admin/platform-mfa-notice";
import { ActionForm } from "@/components/forms/action-form";
import { PageHeader, PageSkeleton } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { changeDemoStatusAction } from "@/lib/actions/prospects";
import { api, readOrForbidden } from "@/lib/api/server";
import { getCurrentUser } from "@/lib/dal";
import { formatDateTime } from "@/lib/format";
import { getDictionary } from "@/lib/i18n/server";
import { LANDING } from "@/lib/landing";

type Query = PageProps<"/[lang]/administration/prospects">["searchParams"];

const PAGE_SIZE = 50;
const STATUSES = ["NEW", "CONTACTED", "QUALIFIED", "CLOSED"] as const;
type DemoStatus = (typeof STATUSES)[number];
const STATUS_LABELS: Record<DemoStatus, [string, string]> = {
  NEW: ["Nouvelle", "New"],
  CONTACTED: ["Contactée", "Contacted"],
  QUALIFIED: ["Qualifiée", "Qualified"],
  CLOSED: ["Close", "Closed"],
};

async function ProspectList({ searchParams }: { searchParams: Query }) {
  const [user, { t, locale }, query] = await Promise.all([getCurrentUser(), getDictionary(), searchParams]);
  if (!user.is_platform_admin) notFound();
  const en = locale === "en";
  const label = (fr: string, english: string) => (en ? english : fr);
  const offset = typeof query.debut === "string" && /^\d{1,8}$/.test(query.debut) ? Number(query.debut) : 0;
  const status = STATUSES.find((value) => value === query.statut);
  const base = `/${locale}/administration/prospects`;

  const page = await readOrForbidden((await api()).GET("/api/v1/platform/demo-requests", {
    params: { query: { limit: PAGE_SIZE, offset, ...(status ? { status } : {}) } },
  }));
  const title = label("Demandes de démonstration", "Demo requests");
  if (page === null) {
    return (
      <main id="main-content" tabIndex={-1}>
        <PageHeader title={title} />
        <PlatformMfaNotice refused locale={locale} />
      </main>
    );
  }
  const sectors = Object.fromEntries(LANDING[locale].demo.sectors);
  const sizes = Object.fromEntries(LANDING[locale].demo.sizes);
  const statusText = (value: string) => {
    const pair = STATUS_LABELS[value as DemoStatus];
    return pair ? label(pair[0], pair[1]) : value;
  };
  const filterHref = (value?: DemoStatus) => (value ? `${base}?statut=${value}` : base);
  const pageHref = (start: number) => `${base}?${status ? `statut=${status}&` : ""}debut=${start}`;

  return (
    <main id="main-content" tabIndex={-1}>
      <PageHeader
        title={title}
        subtitle={label(
          "Prospects reçus par le formulaire public. Données personnelles : usage commercial uniquement.",
          "Prospects received through the public form. Personal data: sales use only.",
        )}
      />
      <nav aria-label={label("Filtrer par statut", "Filter by status")} className="mb-4 flex flex-wrap gap-2">
        {[undefined, ...STATUSES].map((value) => (
          <Link
            key={value ?? "all"}
            href={filterHref(value)}
            aria-current={value === status ? "page" : undefined}
            className="rounded-full border px-3 py-1 text-sm aria-[current=page]:bg-primary aria-[current=page]:text-primary-foreground"
          >
            {value ? statusText(value) : label("Toutes", "All")}
          </Link>
        ))}
      </nav>
      {page.items.length === 0 ? (
        <p className="text-muted-foreground">{label("Aucune demande pour ce filtre.", "No request for this filter.")}</p>
      ) : (
        <ul className="grid gap-4">
          {page.items.map((item) => (
            <li key={item.id}>
              <Card>
                <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-2">
                  <CardTitle className="text-base">
                    {item.company} — {item.full_name}
                  </CardTitle>
                  <Badge variant={item.status === "NEW" ? "default" : "secondary"}>{statusText(item.status)}</Badge>
                </CardHeader>
                <CardContent className="grid gap-3 text-sm">
                  <dl className="grid gap-x-6 gap-y-1 sm:grid-cols-2">
                    <div><dt className="text-muted-foreground inline">{label("Reçue le", "Received")} : </dt><dd className="inline">{formatDateTime(item.created_at, locale)}</dd></div>
                    <div><dt className="text-muted-foreground inline">Email : </dt><dd className="inline break-all"><a className="underline" href={`mailto:${item.email}`}>{item.email}</a></dd></div>
                    <div><dt className="text-muted-foreground inline">{label("Téléphone", "Phone")} : </dt><dd className="inline">{item.phone ?? "—"}</dd></div>
                    <div><dt className="text-muted-foreground inline">{label("Fonction", "Job title")} : </dt><dd className="inline">{item.job_title ?? "—"}</dd></div>
                    <div><dt className="text-muted-foreground inline">{label("Secteur", "Industry")} : </dt><dd className="inline">{sectors[item.sector] ?? item.sector}</dd></div>
                    <div><dt className="text-muted-foreground inline">{label("Taille", "Size")} : </dt><dd className="inline">{sizes[item.company_size] ?? item.company_size}</dd></div>
                  </dl>
                  {item.need ? <p className="whitespace-pre-line rounded-md bg-muted p-3">{item.need}</p> : null}
                  <ActionForm
                    action={changeDemoStatusAction.bind(null, item.id)}
                    submitLabel={label("Mettre à jour", "Update")}
                    pendingLabel={t.common.pending}
                    variant="outline"
                    className="sm:flex-row sm:items-end"
                  >
                    <label className="grid gap-1.5">
                      <span>{t.common.status}</span>
                      <select name="status" defaultValue={item.status} className="min-h-10 rounded-md border bg-background px-3">
                        {STATUSES.map((value) => <option key={value} value={value}>{statusText(value)}</option>)}
                      </select>
                    </label>
                  </ActionForm>
                </CardContent>
              </Card>
            </li>
          ))}
        </ul>
      )}
      <nav aria-label={t.table.pagination} className="mt-6 flex items-center justify-between gap-4 text-sm">
        <span>{t.common.pageRange.replace("{from}", String(page.total === 0 ? 0 : offset + 1)).replace("{to}", String(offset + page.items.length)).replace("{total}", String(page.total))}</span>
        <span className="flex gap-4">
          {offset > 0 ? <Link className="underline" href={pageHref(Math.max(offset - PAGE_SIZE, 0))}>{label("Précédent", "Previous")}</Link> : null}
          {offset + page.items.length < page.total ? <Link className="underline" href={pageHref(offset + PAGE_SIZE)}>{label("Suivant", "Next")}</Link> : null}
        </span>
      </nav>
    </main>
  );
}

export default function ProspectsPage({ searchParams }: { searchParams: Query }) {
  return <Suspense fallback={<PageSkeleton />}><ProspectList searchParams={searchParams} /></Suspense>;
}
