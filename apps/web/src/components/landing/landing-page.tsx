import Image from "next/image";
import Link from "next/link";
import type { ReactNode } from "react";
import {
  ArrowRight,
  Building2,
  Check,
  CircleDashed,
  Cloud,
  FileLock2,
  Fingerprint,
  History,
  Landmark,
  LockKeyhole,
  ShieldCheck,
  Smartphone,
  Users,
  WifiOff,
} from "lucide-react";

import type { LandingContent } from "@/lib/landing";

const SECURITY_ICONS = [Building2, Users, Fingerprint, FileLock2, History, Cloud];
const GUINEA_ICONS = [Landmark, ShieldCheck, WifiOff, Smartphone];

function Section({
  id,
  title,
  subtitle,
  children,
  tone = "plain",
}: {
  id: string;
  title: string;
  subtitle?: string;
  children: ReactNode;
  tone?: "plain" | "muted";
}) {
  return (
    <section
      id={id}
      aria-labelledby={`${id}-title`}
      className={`scroll-mt-20 px-4 py-16 sm:px-6 sm:py-20 ${tone === "muted" ? "bg-slate-50 dark:bg-slate-900/60" : ""}`}
    >
      <div className="mx-auto max-w-6xl">
        <div className="max-w-2xl">
          <h2 id={`${id}-title`} className="text-2xl font-bold tracking-tight text-slate-950 sm:text-3xl dark:text-white">
            {title}
          </h2>
          {subtitle ? <p className="mt-3 text-base leading-7 text-slate-600 dark:text-slate-300">{subtitle}</p> : null}
        </div>
        <div className="mt-10">{children}</div>
      </div>
    </section>
  );
}

/** Aperçu illustratif du tableau de bord : données fictives, annoncées comme telles. */
function ProductIllustration({ content }: { content: LandingContent }) {
  const m = content.mockup;
  const bars = [42, 55, 48, 63, 71, 80];
  return (
    <figure className="relative">
      <div
        role="img"
        aria-label={content.hero.illustrationLabel}
        className="overflow-hidden rounded-2xl border border-white/15 bg-white text-slate-900 shadow-[0_40px_100px_-40px_rgba(0,0,0,0.7)] dark:bg-slate-950 dark:text-slate-100"
      >
        <div className="flex items-center justify-between gap-3 border-b border-slate-200 px-4 py-3 dark:border-slate-800">
          <div className="flex items-center gap-2">
            <span className="size-2.5 rounded-full bg-[#0b2a55] dark:bg-amber-300" />
            <span className="truncate text-sm font-semibold">{m.company}</span>
          </div>
          <span className="shrink-0 rounded-full bg-slate-100 px-2.5 py-1 text-xs text-slate-600 dark:bg-slate-800 dark:text-slate-300">
            {m.period}
          </span>
        </div>
        <div className="grid grid-cols-2 gap-3 p-4">
          {(
            [
              [m.cash, "48 750 000", true],
              [m.revenue, "126 400 000", false],
              [m.result, "18 920 000", false],
              [m.receivables, "22 300 000", false],
            ] as const
          ).map(([label, value, highlight]) => (
            <div
              key={label}
              className={`rounded-xl border p-3 ${highlight ? "border-[#0b2a55] bg-[#0b2a55] text-white dark:border-amber-300/50 dark:bg-amber-300/10" : "border-slate-200 dark:border-slate-800"}`}
            >
              <p className={`text-[11px] ${highlight ? "text-slate-200" : "text-slate-500 dark:text-slate-400"}`}>{label}</p>
              <p className="mt-1 text-sm font-semibold tabular-nums sm:text-base">
                {value} <span className="text-[10px] font-normal opacity-70">GNF</span>
              </p>
            </div>
          ))}
        </div>
        <div className="px-4">
          <p className="text-[11px] text-slate-500 dark:text-slate-400">{m.chart}</p>
          <svg viewBox="0 0 240 64" className="mt-2 h-16 w-full" aria-hidden="true">
            {bars.map((height, index) => (
              <rect
                key={index}
                x={index * 40 + 6}
                y={64 - (height * 64) / 100}
                width="28"
                height={(height * 64) / 100}
                rx="4"
                className={index === bars.length - 1 ? "fill-amber-500" : "fill-[#0b2a55]/80 dark:fill-slate-500"}
              />
            ))}
          </svg>
        </div>
        <div className="mt-3 border-t border-slate-200 px-4 py-3 dark:border-slate-800">
          <p className="text-[11px] text-slate-500 dark:text-slate-400">{m.entries}</p>
          <ul className="mt-2 space-y-1.5">
            {m.rows.map(([label, amount]) => (
              <li key={label} className="flex items-center justify-between gap-3 text-xs">
                <span className="truncate">{label}</span>
                <span className={`shrink-0 tabular-nums ${amount.startsWith("-") ? "text-red-700 dark:text-red-300" : ""}`}>{amount}</span>
              </li>
            ))}
          </ul>
        </div>
      </div>
      <figcaption className="mt-3 text-center text-xs text-slate-300">{content.hero.illustrationNotice}</figcaption>
    </figure>
  );
}

const PRIMARY_BUTTON =
  "inline-flex min-h-12 items-center justify-center gap-2 rounded-xl bg-amber-400 px-5 text-base font-semibold text-[#03142f] shadow-sm transition-colors hover:bg-amber-300 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-amber-300 motion-reduce:transition-none";
const SECONDARY_BUTTON =
  "inline-flex min-h-12 items-center justify-center gap-2 rounded-xl border border-white/30 px-5 text-base font-semibold text-white transition-colors hover:bg-white/10 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white motion-reduce:transition-none";

export function LandingPage({
  content,
  languageControl,
  themeControl,
  demoForm,
}: {
  content: LandingContent;
  /** Sélecteur de langue (composant client existant) : en-tête et pied de page. */
  languageControl?: ReactNode;
  /** Sélecteur de thème : pied de page. */
  themeControl?: ReactNode;
  /** Formulaire de demande de démonstration (Server Action), section « #demo ». */
  demoForm?: ReactNode;
}) {
  const c = content;
  const anchors = [
    ["#produit", c.nav.product],
    ["#fonctionnalites", c.nav.modules],
    ["#guinee", c.nav.guinea],
    ["#securite", c.nav.security],
    ["#offres", c.nav.pricing],
    ["#faq", c.nav.faq],
  ] as const;
  return (
    <div className="flex flex-1 flex-col bg-white dark:bg-slate-950">
      <header className="sticky top-0 z-40 border-b border-white/10 bg-[#010e2c]/95 text-white backdrop-blur supports-[backdrop-filter]:bg-[#010e2c]/85">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <Link href="/" className="flex shrink-0 items-center gap-2 rounded-lg font-semibold focus-visible:outline-2 focus-visible:outline-amber-300">
            <Image src="/icons/icon-192.png" width={36} height={36} alt="" className="size-9 rounded-lg" />
            <span className="text-base sm:text-lg">Kora Finance</span>
          </Link>
          <nav aria-label={c.nav.menu} className="hidden xl:block">
            <ul className="flex items-center gap-1 text-sm">
              {anchors.map(([href, label]) => (
                <li key={href}>
                  <a href={href} className="rounded-lg px-3 py-2 whitespace-nowrap text-slate-200 hover:bg-white/10 hover:text-white focus-visible:outline-2 focus-visible:outline-amber-300">
                    {label}
                  </a>
                </li>
              ))}
            </ul>
          </nav>
          <div className="flex items-center gap-2">
            {languageControl ? <div className="hidden xl:block">{languageControl}</div> : null}
            <Link href="/connexion" className="hidden min-h-11 items-center rounded-lg px-3 text-sm font-medium whitespace-nowrap text-slate-100 hover:bg-white/10 focus-visible:outline-2 focus-visible:outline-amber-300 sm:inline-flex">
              {c.nav.login}
            </Link>
            <Link href="/inscription" className="inline-flex min-h-11 items-center rounded-lg bg-amber-400 px-3 text-sm font-semibold whitespace-nowrap text-[#03142f] hover:bg-amber-300 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-amber-300 sm:px-4">
              {c.nav.signup}
            </Link>
          </div>
        </div>
        <nav aria-label={c.nav.menu} className="border-t border-white/10 xl:hidden">
          <ul className="mx-auto flex max-w-6xl gap-1 overflow-x-auto px-3 py-1.5 text-sm [scrollbar-width:none]">
            <li className="sm:hidden">
              <Link href="/connexion" className="inline-flex min-h-10 items-center whitespace-nowrap rounded-lg px-3 font-medium text-amber-300">
                {c.nav.login}
              </Link>
            </li>
            {anchors.map(([href, label]) => (
              <li key={href}>
                <a href={href} className="inline-flex min-h-10 items-center whitespace-nowrap rounded-lg px-3 text-slate-200 hover:bg-white/10">
                  {label}
                </a>
              </li>
            ))}
          </ul>
        </nav>
      </header>

      <main id="main-content" tabIndex={-1} className="flex-1 focus:outline-none">
        <section id="produit" aria-labelledby="hero-title" className="relative isolate scroll-mt-28 overflow-hidden bg-[#010e2c] px-4 pt-14 pb-20 text-white sm:px-6 sm:pt-20 sm:pb-24">
          <div aria-hidden="true" className="pointer-events-none absolute -top-40 right-[-10%] -z-10 h-[36rem] w-[36rem] rounded-full bg-[radial-gradient(closest-side,#0b3d7a,transparent)]" />
          <div aria-hidden="true" className="pointer-events-none absolute bottom-[-30%] left-[-15%] -z-10 h-[30rem] w-[30rem] rounded-full bg-[radial-gradient(closest-side,rgba(251,191,36,0.16),transparent)]" />
          <div className="mx-auto grid max-w-6xl items-center gap-12 lg:grid-cols-[1.1fr_1fr]">
            <div>
              <p className="text-xs font-semibold tracking-[0.18em] text-amber-300 uppercase">{c.hero.eyebrow}</p>
              <h1 id="hero-title" className="mt-4 text-4xl leading-[1.1] font-bold tracking-tight text-balance sm:text-5xl lg:text-6xl">
                {c.hero.title}
              </h1>
              <p className="mt-6 max-w-xl text-base leading-7 text-slate-300 sm:text-lg sm:leading-8">{c.hero.subtitle}</p>
              <div className="mt-8 flex flex-col gap-3 sm:flex-row">
                <a href="#demo" className={PRIMARY_BUTTON}>
                  {c.demo.cta}
                  <ArrowRight aria-hidden="true" className="size-4" />
                </a>
                <a href="#fonctionnalites" className={SECONDARY_BUTTON}>
                  {c.hero.secondary}
                </a>
              </div>
              <ul className="mt-8 grid gap-2 text-sm text-slate-200 sm:grid-cols-3">
                {c.hero.points.map((point) => (
                  <li key={point} className="flex items-start gap-2">
                    <Check aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-amber-300" />
                    {point}
                  </li>
                ))}
              </ul>
            </div>
            <ProductIllustration content={c} />
          </div>
        </section>

        <section aria-labelledby="preuves-title" className="border-b border-slate-200 px-4 py-12 sm:px-6 dark:border-slate-800">
          <div className="mx-auto max-w-6xl">
            <h2 id="preuves-title" className="text-sm font-semibold tracking-wide text-slate-500 uppercase dark:text-slate-400">
              {c.proof.title}
            </h2>
            <ul className="mt-6 grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
              {c.proof.items.map((item) => (
                <li key={item.title}>
                  <p className="font-semibold text-slate-950 dark:text-white">{item.title}</p>
                  <p className="mt-1 text-sm leading-6 text-slate-600 dark:text-slate-300">{item.body}</p>
                </li>
              ))}
            </ul>
          </div>
        </section>

        <Section id="fonctionnalites" title={c.modules.title} subtitle={c.modules.subtitle}>
          <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {c.modules.items.map((module) => {
              const available = module.status === "available";
              return (
                <li
                  key={module.id}
                  data-module={module.id}
                  data-status={module.status}
                  className={`flex flex-col rounded-2xl border p-5 ${available ? "border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900" : "border-dashed border-slate-300 bg-slate-50/60 dark:border-slate-700 dark:bg-slate-900/40"}`}
                >
                  <span
                    className={`inline-flex w-fit items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ${available ? "bg-emerald-50 text-emerald-800 dark:bg-emerald-400/10 dark:text-emerald-300" : "bg-slate-200/70 text-slate-700 dark:bg-slate-800 dark:text-slate-300"}`}
                  >
                    {available ? <Check aria-hidden="true" className="size-3.5" /> : <CircleDashed aria-hidden="true" className="size-3.5" />}
                    {available ? c.modules.available : c.modules.planned}
                  </span>
                  <h3 className="mt-4 text-lg font-semibold text-slate-950 dark:text-white">{module.title}</h3>
                  <p className="mt-2 text-sm leading-6 text-slate-600 dark:text-slate-300">{module.body}</p>
                </li>
              );
            })}
          </ul>
        </Section>

        <Section id="profils" title={c.audiences.title} tone="muted">
          <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {c.audiences.items.map((item) => (
              <li key={item.title} className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
                <h3 className="font-semibold text-slate-950 dark:text-white">{item.title}</h3>
                <p className="mt-2 text-sm leading-6 text-slate-600 dark:text-slate-300">{item.body}</p>
              </li>
            ))}
          </ul>
        </Section>

        <Section id="guinee" title={c.guinea.title} subtitle={c.guinea.subtitle}>
          <ul className="grid gap-6 sm:grid-cols-2">
            {c.guinea.items.map((item, index) => {
              const Icon = GUINEA_ICONS[index % GUINEA_ICONS.length] ?? Landmark;
              return (
                <li key={item.title} className="flex gap-4">
                  <span aria-hidden="true" className="grid size-11 shrink-0 place-items-center rounded-xl bg-[#0b2a55] text-amber-300 dark:bg-amber-300/10">
                    <Icon className="size-5" />
                  </span>
                  <div>
                    <h3 className="font-semibold text-slate-950 dark:text-white">{item.title}</h3>
                    <p className="mt-1 text-sm leading-6 text-slate-600 dark:text-slate-300">{item.body}</p>
                  </div>
                </li>
              );
            })}
          </ul>
        </Section>

        <Section id="securite" title={c.security.title} subtitle={c.security.subtitle} tone="muted">
          <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {c.security.items.map((item, index) => {
              const Icon = SECURITY_ICONS[index % SECURITY_ICONS.length] ?? ShieldCheck;
              return (
                <li key={item.title} className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
                  <Icon aria-hidden="true" className="size-5 text-[#0b2a55] dark:text-amber-300" />
                  <h3 className="mt-3 font-semibold text-slate-950 dark:text-white">{item.title}</h3>
                  <p className="mt-2 text-sm leading-6 text-slate-600 dark:text-slate-300">{item.body}</p>
                </li>
              );
            })}
          </ul>
          <p className="mt-6 flex items-start gap-2 text-sm text-slate-600 dark:text-slate-300">
            <LockKeyhole aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
            {c.security.notice}
          </p>
        </Section>

        <Section id="offres" title={c.pricing.title} subtitle={c.pricing.subtitle}>
          <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {c.pricing.offers.map((offer) => (
              <li key={offer.id} data-offer={offer.id} className="flex flex-col rounded-2xl border border-slate-200 p-5 dark:border-slate-800">
                <h3 className="text-lg font-semibold text-slate-950 dark:text-white">{offer.name}</h3>
                <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">{offer.audience}</p>
                <p className="mt-6 text-2xl font-bold text-slate-950 dark:text-white">{offer.price ?? c.pricing.onQuote}</p>
                <a
                  href="#demo"
                  className="mt-6 inline-flex min-h-11 items-center justify-center rounded-xl border border-[#0b2a55] px-4 text-sm font-semibold text-[#0b2a55] hover:bg-[#0b2a55] hover:text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#0b2a55] dark:border-amber-300 dark:text-amber-300 dark:hover:bg-amber-300 dark:hover:text-[#03142f]"
                >
                  {c.pricing.cta}
                </a>
              </li>
            ))}
          </ul>
          <p className="mt-6 text-sm text-slate-600 dark:text-slate-300">{c.pricing.notice}</p>
        </Section>

        <Section id="faq" title={c.faq.title} tone="muted">
          <div className="divide-y divide-slate-200 rounded-2xl border border-slate-200 bg-white dark:divide-slate-800 dark:border-slate-800 dark:bg-slate-900">
            {c.faq.items.map((item) => (
              <details key={item.question} className="group px-5 py-4">
                <summary className="flex min-h-8 cursor-pointer list-none items-center justify-between gap-4 font-medium text-slate-950 marker:hidden dark:text-white">
                  {item.question}
                  <span aria-hidden="true" className="text-xl text-slate-400 transition-transform group-open:rotate-45 motion-reduce:transition-none">
                    +
                  </span>
                </summary>
                <p className="mt-3 text-sm leading-6 text-slate-600 dark:text-slate-300">{item.answer}</p>
              </details>
            ))}
          </div>
        </Section>

        <Section id="demo" title={c.demo.title} subtitle={c.demo.subtitle}>
          <div className="relative max-w-3xl rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-8 dark:border-slate-800 dark:bg-slate-900">
            {demoForm}
          </div>
        </Section>

        <section aria-labelledby="cta-title" className="bg-[#010e2c] px-4 py-16 text-white sm:px-6">
          <div className="mx-auto flex max-w-6xl flex-col items-start justify-between gap-6 md:flex-row md:items-center">
            <div className="max-w-xl">
              <h2 id="cta-title" className="text-2xl font-bold tracking-tight sm:text-3xl">{c.finalCta.title}</h2>
              <p className="mt-3 text-slate-300">{c.finalCta.body}</p>
            </div>
            <div className="flex w-full flex-col gap-3 sm:w-auto sm:flex-row">
              <a href="#demo" className={PRIMARY_BUTTON}>{c.demo.cta}</a>
              <Link href="/inscription" className={SECONDARY_BUTTON}>{c.finalCta.primary}</Link>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-slate-200 px-4 py-10 sm:px-6 dark:border-slate-800">
        <div className="mx-auto grid max-w-6xl gap-8 md:grid-cols-[2fr_1fr_1fr]">
          <div>
            <Image src="/brand/kfg-officiel.webp" width={1774} height={887} alt="Kora Finance" className="h-auto w-40 rounded-lg bg-[#010e2c]" />
            <p className="mt-4 max-w-sm text-sm leading-6 text-slate-600 dark:text-slate-300">{c.footer.about}</p>
            <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">{c.footer.publisher}</p>
          </div>
          <nav aria-label={c.footer.product}>
            <p className="text-sm font-semibold text-slate-950 dark:text-white">{c.footer.product}</p>
            <ul className="mt-3 space-y-2 text-sm">
              {anchors.slice(1).map(([href, label]) => (
                <li key={href}><a href={href} className="text-slate-600 hover:text-slate-950 dark:text-slate-300 dark:hover:text-white">{label}</a></li>
              ))}
            </ul>
          </nav>
          <div>
            <p className="text-sm font-semibold text-slate-950 dark:text-white">{c.footer.account}</p>
            <ul className="mt-3 space-y-2 text-sm">
              <li><Link href="/connexion" className="text-slate-600 hover:text-slate-950 dark:text-slate-300 dark:hover:text-white">{c.nav.login}</Link></li>
              <li><Link href="/inscription" className="text-slate-600 hover:text-slate-950 dark:text-slate-300 dark:hover:text-white">{c.nav.signup}</Link></li>
            </ul>
            {languageControl || themeControl ? (
              <div className="mt-6 flex flex-wrap items-center gap-2">
                {themeControl}
                {languageControl ? <div className="xl:hidden">{languageControl}</div> : null}
              </div>
            ) : null}
          </div>
        </div>
        <p className="mx-auto mt-10 max-w-6xl text-xs text-slate-500 dark:text-slate-400">
          © DSIG Consulting — Kora Finance. {c.footer.rights}
        </p>
      </footer>
    </div>
  );
}
