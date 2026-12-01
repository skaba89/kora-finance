import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { ActionForm } from "@/components/forms/action-form";
import { Field } from "@/components/forms/field";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { loginAction } from "@/lib/actions/auth";
import { getDictionary } from "@/lib/i18n/server";

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getDictionary();
  return { title: t.auth.loginTitle };
}

async function Notice({ searchParams }: { searchParams: PageProps<"/[lang]/connexion">["searchParams"] }) {
  const { t } = await getDictionary();
  const params = await searchParams;
  const message = params.inscrit
    ? t.auth.registered
    : params.reinitialise
      ? t.auth.passwordReset
      : params.deconnecte
        ? t.auth.loggedOut
        : null;
  return message ? (
    <p role="status" className="rounded-md bg-teal-50 px-3 py-2 text-sm text-teal-900">
      {message}
    </p>
  ) : null;
}

/**
 * Formulaire rendu en un seul bloc avec la destination de retour : sur réseau lent,
 * il ne doit pas pouvoir être envoyé avant que le champ « suivant » soit arrivé.
 */
async function LoginForm({ searchParams }: { searchParams: PageProps<"/[lang]/connexion">["searchParams"] }) {
  const [{ t }, params] = await Promise.all([getDictionary(), searchParams]);
  const next = typeof params.suivant === "string" ? params.suivant : "";
  return (
    <ActionForm action={loginAction} submitLabel={t.auth.loginButton} pendingLabel={t.common.pending}>
      <input type="hidden" name="suivant" value={next} />
      <Field label={t.auth.email} name="email" type="email" autoComplete="username" required />
      <Field label={t.auth.password} name="password" type="password" autoComplete="current-password" required />
    </ActionForm>
  );
}

export default async function LoginPage(props: PageProps<"/[lang]/connexion">) {
  const { t, locale } = await getDictionary();
  const french = locale === "fr";

  return (
    <Card className="border border-emerald-950/10 shadow-[0_24px_70px_-36px_rgba(6,78,59,0.35)] dark:border-emerald-300/15">
      <CardHeader className="relative -mt-4 gap-3 overflow-hidden bg-gradient-to-br from-emerald-950 via-teal-900 to-emerald-800 px-6 pb-6 pt-7 text-white">
        <div aria-hidden="true" className="pointer-events-none absolute -right-14 -top-20 h-52 w-52 rounded-full border border-white/15" />
        <div aria-hidden="true" className="pointer-events-none absolute -right-4 -top-12 h-36 w-36 rounded-full border border-white/10" />
        <div className="relative flex items-center gap-3">
          <div aria-hidden="true" className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-white/25 bg-white/15 text-xl font-bold tracking-tighter shadow-inner">
            K
          </div>
          <div>
            <p className="text-base font-bold tracking-tight">Kora Finance</p>
            <p className="text-xs font-medium text-emerald-100/85">
              {french ? "Comptabilité et pilotage" : "Accounting and financial management"}
            </p>
          </div>
        </div>
        <div className="relative pt-3">
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-emerald-100/80">
            {french ? "Votre espace sécurisé" : "Your secure workspace"}
          </p>
          <CardTitle className="mt-2 text-2xl font-semibold leading-tight text-white">
            <h1>{t.auth.loginTitle}</h1>
          </CardTitle>
          <CardDescription className="mt-2 text-sm leading-relaxed text-emerald-50/85">
            {t.auth.loginSubtitle}
          </CardDescription>
        </div>
      </CardHeader>
      <CardContent className="flex flex-col gap-4 px-6 pb-1 pt-2">
        <Suspense>
          <Notice searchParams={props.searchParams} />
        </Suspense>
        <Suspense fallback={<div className="bg-muted h-48 animate-pulse rounded" />}>
          <LoginForm searchParams={props.searchParams} />
        </Suspense>
        <Link href="/mot-de-passe-oublie" className="text-sm font-medium text-primary underline-offset-4 hover:underline focus-visible:underline">
          {t.auth.forgotLink}
        </Link>
        <p className="text-muted-foreground text-sm">
          {t.auth.noAccount}{" "}
          <Link href="/inscription" className="font-medium text-foreground underline underline-offset-4">
            {t.auth.registerLink}
          </Link>
        </p>
      </CardContent>
      <CardFooter className="mt-2 justify-center bg-emerald-950/[0.035] px-5 py-4 text-center dark:bg-emerald-100/[0.04]">
        <p className="text-muted-foreground text-xs leading-relaxed">
          {french ? "Conçu et développé par l’équipe " : "Designed and developed by the "}
          <a
            href="https://dsig-consulting.com"
            target="_blank"
            rel="noopener noreferrer"
            className="font-semibold text-primary underline-offset-4 hover:underline focus-visible:underline"
          >
            DSIG Consulting
          </a>
        </p>
      </CardFooter>
    </Card>
  );
}
