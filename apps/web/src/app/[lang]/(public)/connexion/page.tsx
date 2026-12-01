import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";
import { Suspense } from "react";

import { ActionForm } from "@/components/forms/action-form";
import { Field } from "@/components/forms/field";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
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
    <p role="status" className="rounded-lg border border-teal-200 bg-teal-50 px-4 py-3 text-sm text-teal-900">
      {message}
    </p>
  ) : null;
}

/** Le champ de redirection est rendu avec le formulaire afin de préserver les parcours lents. */
async function LoginForm({ searchParams }: { searchParams: PageProps<"/[lang]/connexion">["searchParams"] }) {
  const [{ t }, params] = await Promise.all([getDictionary(), searchParams]);
  const next = typeof params.suivant === "string" ? params.suivant : "";
  return (
    <ActionForm
      action={loginAction}
      submitLabel={t.auth.loginButton}
      pendingLabel={t.common.pending}
      className="gap-5 [&_button[type=submit]]:min-h-12 [&_button[type=submit]]:w-full [&_button[type=submit]]:rounded-xl [&_button[type=submit]]:font-semibold"
    >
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
    <section
      aria-label={french ? "Connexion à Kora Finance Guinée" : "Sign in to Kora Finance Guinea"}
      className="relative left-1/2 w-[calc(100vw-2rem)] max-w-[1120px] -translate-x-1/2 overflow-hidden rounded-[1.75rem] border border-slate-200/80 bg-white shadow-[0_30px_95px_-50px_rgba(15,23,42,0.5)] dark:border-slate-700 dark:bg-slate-950 lg:grid lg:min-h-[640px] lg:grid-cols-[1.08fr_0.92fr]"
    >
      <div className="relative isolate flex flex-col justify-between overflow-hidden bg-[#03142f] px-6 py-8 text-white sm:px-10 sm:py-10 lg:px-12 lg:py-12">
        <div aria-hidden="true" className="pointer-events-none absolute -right-36 -top-36 -z-10 h-96 w-96 rounded-full bg-[#1f5490]/20 blur-3xl" />
        <div aria-hidden="true" className="pointer-events-none absolute -bottom-28 -left-28 -z-10 h-96 w-96 rounded-full bg-amber-400/10 blur-3xl" />
        <div className="flex items-center justify-between gap-3">
          <span className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/5 px-3 py-1.5 text-xs font-medium tracking-wide text-slate-200">
            <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-amber-300" />
            Kora Finance Guinée
          </span>
          <span className="text-[11px] font-medium uppercase tracking-[0.2em] text-amber-200/85">KFG</span>
        </div>

        <div className="py-6 lg:py-10">
          <Image
            src="/brand/kfg-officiel.webp"
            width={1774}
            height={887}
            priority
            alt={french ? "Logo officiel KFG — Kora Finance Guinée" : "Official KFG — Kora Finance Guinea logo"}
            className="mx-auto h-auto w-full max-w-[580px] object-contain"
          />
          <div className="mx-auto mt-6 max-w-lg text-center lg:mt-8">
            <h2 className="text-2xl font-semibold leading-tight tracking-tight text-white sm:text-3xl">
              {french ? "Votre gestion financière, plus claire." : "Financial clarity for your business."}
            </h2>
            <p className="mt-3 text-sm leading-7 text-slate-300 sm:text-base">
              {french
                ? "Pilotez vos opérations, votre comptabilité et votre trésorerie depuis un espace unifié."
                : "Manage your operations, accounting and cash flow in one unified workspace."}
            </p>
          </div>
        </div>

        <div className="border-t border-white/15 pt-5 text-xs text-slate-300">
          {french ? "Une solution pensée pour les entreprises." : "Built for businesses."}
        </div>
      </div>

      <div className="flex min-w-0 flex-col justify-center px-5 py-8 sm:px-10 sm:py-12 lg:px-12">
        <Card className="gap-0 rounded-none bg-transparent py-0 shadow-none ring-0">
          <CardHeader className="gap-2 px-0 pb-8">
            <span className="text-xs font-semibold uppercase tracking-[0.18em] text-emerald-700 dark:text-emerald-300">
              {french ? "Espace client" : "Client workspace"}
            </span>
            <CardTitle className="text-3xl font-semibold tracking-tight text-slate-950 dark:text-white">
              <h1>{t.auth.loginTitle}</h1>
            </CardTitle>
            <CardDescription className="text-sm leading-6">{t.auth.loginSubtitle}</CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-5 px-0">
            <Suspense>
              <Notice searchParams={props.searchParams} />
            </Suspense>
            <Suspense fallback={<div className="bg-muted h-48 animate-pulse rounded-xl" />}>
              <LoginForm searchParams={props.searchParams} />
            </Suspense>
            <Link href="/mot-de-passe-oublie" className="w-fit text-sm font-medium text-primary underline-offset-4 hover:underline focus-visible:underline">
              {t.auth.forgotLink}
            </Link>
            <p className="text-muted-foreground text-sm">
              {t.auth.noAccount}{" "}
              <Link href="/inscription" className="font-medium text-foreground underline underline-offset-4">
                {t.auth.registerLink}
              </Link>
            </p>
          </CardContent>
        </Card>
        <footer className="mt-10 border-t border-slate-200 pt-5 text-center text-xs leading-6 text-slate-600 dark:border-slate-700 dark:text-slate-300">
          {french ? "Conçu et développé par l’équipe " : "Designed and developed by the "}
          <a
            href="https://dsig-consulting.com"
            target="_blank"
            rel="noopener noreferrer"
            className="font-semibold text-emerald-800 underline-offset-4 hover:underline focus-visible:underline dark:text-emerald-300"
          >
            DSIG Consulting
          </a>
        </footer>
      </div>
    </section>
  );
}
