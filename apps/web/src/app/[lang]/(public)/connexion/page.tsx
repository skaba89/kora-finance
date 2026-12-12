import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";
import { Suspense } from "react";

import { ActionForm } from "@/components/forms/action-form";
import { Field } from "@/components/forms/field";
import { PasswordField } from "@/components/forms/password-field";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { loginAction } from "@/lib/actions/auth";
import { getDictionary } from "@/lib/i18n/server";
import { cn } from "@/lib/utils";

const INPUT_CLASS =
  "min-h-12 rounded-xl border-slate-500 px-3.5 hover:border-slate-700 focus-visible:border-primary focus-visible:ring-primary/60 dark:border-slate-500 dark:hover:border-slate-300";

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
      className="gap-5 [&_button[type=submit]]:min-h-12 [&_button[type=submit]]:w-full [&_button[type=submit]]:rounded-xl [&_button[type=submit]]:text-base [&_button[type=submit]]:font-semibold [&_button[type=submit]]:shadow-md [&_button[type=submit]]:hover:shadow-lg [&_button[type=submit]]:focus-visible:ring-primary/60"
    >
      <input type="hidden" name="suivant" value={next} />
      <Field label={t.auth.email} name="email" type="email" autoComplete="username" required className={INPUT_CLASS} />
      <PasswordField
        label={t.auth.password}
        name="password"
        showLabel={t.auth.showPassword}
        hideLabel={t.auth.hidePassword}
        autoComplete="current-password"
        required
        className={cn(INPUT_CLASS, "pr-12")}
      />
    </ActionForm>
  );
}

export default async function LoginPage(props: PageProps<"/[lang]/connexion">) {
  const { t, locale } = await getDictionary();
  const french = locale === "fr";

  return (
    // Charte KFG (marine et or) appliquée par les tokens, limitée à cette section.
    <section
      data-login
      aria-label={french ? "Connexion à Kora Finance Guinée" : "Sign in to Kora Finance Guinea"}
      className="relative left-1/2 w-[calc(100vw-1.5rem)] max-w-[1240px] -translate-x-1/2 overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-[0_30px_90px_-45px_rgba(3,20,47,0.55)] [--primary:#0b2a55] [--ring:#b45309] sm:w-[calc(100vw-3rem)] lg:grid lg:min-h-[min(44rem,calc(100dvh-5.5rem))] lg:grid-cols-2 dark:border-slate-700 dark:bg-slate-950 dark:[--primary-foreground:#03142f] dark:[--primary:#fcd34d] dark:[--ring:#fcd34d]"
    >
      <div className="relative isolate flex flex-col justify-center overflow-hidden bg-[#010e2c] px-4 py-4 text-white sm:px-8 sm:py-8 lg:px-10">
        <div className="flex flex-col justify-center lg:flex-1">
          {/* L’image porte son propre fond : ses bords sont fondus dans le panneau, le logo reste intact. */}
          <div className="relative -mx-4 sm:mx-0 lg:-mx-10">
            <div aria-hidden="true" className="pointer-events-none absolute -top-[45%] left-[38%] -z-10 h-[110%] w-[75%] bg-[radial-gradient(closest-side,#003a76,transparent)]" />
            <div aria-hidden="true" className="pointer-events-none absolute top-[40%] -left-[25%] -z-10 h-[110%] w-[85%] bg-[radial-gradient(closest-side,#01285a,transparent)]" />
            <Image
              src="/brand/kfg-officiel.webp"
              width={1774}
              height={887}
              priority
              alt={french ? "Logo officiel KFG — Kora Finance Guinée" : "Official KFG — Kora Finance Guinea logo"}
              className="mx-auto h-auto w-full max-w-[366px] object-contain [mask-image:linear-gradient(to_right,transparent,black_12%,black_88%,transparent),linear-gradient(to_bottom,transparent,black_3.5%,black_92%,transparent)] mask-intersect sm:max-w-[480px] lg:max-w-[600px]"
            />
          </div>
          <div className="mx-auto mt-6 hidden max-w-lg text-center sm:block">
            <p className="text-2xl font-semibold leading-tight tracking-tight text-white sm:text-3xl">
              {french ? "Votre gestion financière, plus claire." : "Financial clarity for your business."}
            </p>
            <p className="mt-3 text-sm leading-7 text-slate-300 sm:text-base">
              {french
                ? "Pilotez vos opérations, votre comptabilité et votre trésorerie depuis un espace unifié."
                : "Manage your operations, accounting and cash flow in one unified workspace."}
            </p>
          </div>
        </div>

        <div className="hidden border-t border-white/15 pt-4 text-center text-xs text-slate-300 lg:block">
          {french ? "Une solution pensée pour les entreprises." : "Built for businesses."}
        </div>
      </div>

      <div className="flex min-w-0 flex-col justify-center px-5 py-6 sm:px-10 sm:py-8 lg:px-14 xl:px-16">
        <Card className="gap-0 overflow-visible rounded-none bg-transparent py-0 shadow-none ring-0">
          <CardHeader className="gap-2 px-0 pb-6">
            <span className="text-xs font-semibold uppercase tracking-[0.18em] text-amber-800 dark:text-amber-300">
              {french ? "Espace client" : "Client workspace"}
            </span>
            <CardTitle className="text-3xl font-bold tracking-tight text-slate-950 dark:text-white">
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
            <Link
              href="/mot-de-passe-oublie"
              className="w-fit rounded-sm text-sm font-medium text-primary underline-offset-4 hover:underline focus-visible:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
            >
              {t.auth.forgotLink}
            </Link>
            <p className="text-muted-foreground text-sm">
              {t.auth.noAccount}{" "}
              <Link
                href="/inscription"
                className="rounded-sm font-medium text-foreground underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
              >
                {t.auth.registerLink}
              </Link>
            </p>
          </CardContent>
        </Card>
        <footer className="mt-6 border-t border-slate-200 pt-5 text-center text-xs leading-6 text-slate-600 dark:border-slate-700 dark:text-slate-300">
          {french ? "Conçu et développé par l’équipe " : "Designed and developed by the "}
          <a
            href="https://dsig-consulting.com"
            target="_blank"
            rel="noopener noreferrer"
            className="rounded-sm font-semibold text-primary underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
          >
            DSIG Consulting
          </a>
        </footer>
      </div>
    </section>
  );
}
