import { LocaleSwitcher } from "@/components/locale-switcher";
import { SkipLink } from "@/components/skip-link";
import { ThemeSelector } from "@/components/theme-preference";
import { getDictionary } from "@/lib/i18n/server";

export default async function PublicLayout({ children }: LayoutProps<"/[lang]">) {
  const { t, locale } = await getDictionary();
  return (
    <div className="flex flex-1 flex-col">
      <SkipLink label={t.common.skipToContent} />
      <header className="flex flex-wrap items-center justify-end gap-2 px-3 py-2 sm:px-6">
        <div className="flex flex-wrap items-center gap-2">
          <ThemeSelector labels={t.theme} variant="pill" />
          <LocaleSwitcher current={locale} label={t.nav.language} variant="segmented" />
        </div>
      </header>
      <main id="main-content" tabIndex={-1} className="flex flex-1 items-start justify-center px-4 py-8 has-data-login:pt-1 has-data-login:pb-4 sm:items-center">
        <div className="w-full max-w-sm">{children}</div>
      </main>
    </div>
  );
}
