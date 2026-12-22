"use client";

import { useEffect, useId, useRef, useState, useSyncExternalStore } from "react";
import { usePathname } from "next/navigation";
import { flushSync } from "react-dom";
import { ArrowLeftRight, BookOpen, Split, Building2, CalendarDays, ChartColumn, ChevronDown, ClipboardList, FileText, LayoutDashboard, Menu, PanelLeftClose, PanelLeftOpen, Receipt, Search, ShieldCheck, ShoppingCart, Users, Wallet, WifiOff, X, Package, PiggyBank, IdCard, Landmark, ListChecks, MessageCircleQuestion, Bot } from "lucide-react";

import { NavLink } from "@/components/nav-link";
import { filterNavigation, type NavigationGroup } from "@/lib/company-navigation";

const icons = { dashboard: LayoutDashboard, sales: Receipt, purchases: ShoppingCart, partners: Users, treasury: Wallet, forecast: ChartColumn, guided: FileText, entries: ClipboardList, balance: ChartColumn, ledger: BookOpen, lettering: ArrowLeftRight, statements: ChartColumn, company: Building2, calendar: CalendarDays, taxes: Receipt, audit: ShieldCheck, offline: WifiOff, switch: ArrowLeftRight, budgets: PiggyBank, assets: Package, analytics: Split, payroll: IdCard, funding: Landmark, review: ListChecks, assistant: MessageCircleQuestion, agents: Bot };

const subscribe = () => () => {};

type Labels = { mainMenu: string; searchModules: string; noModules: string; expandSidebar: string; collapseSidebar: string; openMenu: string; closeMenu: string };

export function CompanyNavigation({ groups, labels, header }: { groups: NavigationGroup[]; labels: Labels; header: React.ReactNode }) {
  const [query, setQuery] = useState("");
  const [compact, setCompact] = useState(false);
  // Téléphone : menu fermé par défaut et refermé après chaque navigation, sinon
  // ~1 600 px de navigation précèdent le contenu de chaque page (recette P14 du
  // 13 déc. 2026, 360 px). Sans effet au-dessus de 48rem (globals.css).
  const [mobileOpen, setMobileOpen] = useState(false);
  const [collapsedGroups, setCollapsedGroups] = useState<string[]>([]);
  const menuId = useId();
  const input = useRef<HTMLInputElement>(null);
  const mobileToggle = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        flushSync(() => { setCompact(false); setMobileOpen(true); });
        input.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  const routedPath = usePathname();
  const pathname = useSyncExternalStore(subscribe, () => routedPath ? window.location.pathname : null, () => null);
  const filtered = filterNavigation(groups, query);
  return (
    <nav aria-label={labels.mainMenu} onKeyDown={event => {
      if (event.key === "Escape" && mobileOpen && mobileToggle.current?.getClientRects().length && !query) {
        event.preventDefault();
        setMobileOpen(false);
        mobileToggle.current.focus();
      }
    }} className="company-navigation" data-compact={compact} data-mobile-open={mobileOpen}>
      <div className="flex min-w-0 items-start gap-1">
        <div className="company-navigation-header min-w-0 flex-1">{header}</div>
        <button type="button" className="hover:bg-accent hidden size-10 shrink-0 items-center justify-center rounded-lg md:flex" aria-label={compact ? labels.expandSidebar : labels.collapseSidebar} title={compact ? labels.expandSidebar : labels.collapseSidebar} aria-pressed={compact} onClick={() => { setCompact(!compact); setQuery(""); }}>
          {compact ? <PanelLeftOpen aria-hidden className="size-5" /> : <PanelLeftClose aria-hidden className="size-5" />}
        </button>
        <button ref={mobileToggle} type="button" className="hover:bg-accent flex size-11 shrink-0 items-center justify-center rounded-lg md:hidden" aria-label={mobileOpen ? labels.closeMenu : labels.openMenu} aria-expanded={mobileOpen} aria-controls={menuId} onClick={() => { setMobileOpen(!mobileOpen); setQuery(""); }}>
          {mobileOpen ? <X aria-hidden className="size-5" /> : <Menu aria-hidden className="size-5" />}
        </button>
      </div>
      <div id={menuId} className="company-navigation-content">
      <div className="company-navigation-search relative mb-2 md:mb-3">
        <Search aria-hidden className="text-muted-foreground pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2" />
        <input ref={input} type="search" aria-label={labels.searchModules} enterKeyHint="search" autoComplete="off" autoCorrect="off" spellCheck={false} placeholder={labels.searchModules} value={query} onChange={event => setQuery(event.target.value)} onKeyDown={event => { if (event.key === "Escape") setQuery(""); }} className="border-input bg-background h-11 w-full rounded-lg border pl-9 pr-2 text-base md:h-10 md:text-sm" />
      </div>
      <div className="flex flex-col gap-2 border-b pb-3 md:border-0 md:pb-0">
        {filtered.map(group => {
          const groupId = `${menuId}-${group.items[0]?.href.replace(/[^a-zA-Z0-9]/g, "-")}`;
          const containsActive = group.items.some(item => pathname !== null && (pathname === item.href || (!item.exact && pathname.startsWith(`${item.href}/`))));
          const expanded = containsActive || compact || Boolean(query.trim()) || !collapsedGroups.includes(group.label);
          return (
          <div key={group.label || group.items[0]?.href} className="flex min-w-0 flex-col gap-1">
            {group.label && <button type="button" className="company-navigation-group text-muted-foreground hover:bg-accent mt-2 flex min-h-9 items-center justify-between gap-2 rounded-md px-3 text-left text-xs font-semibold uppercase tracking-wide" aria-expanded={expanded} aria-controls={groupId} disabled={containsActive || Boolean(query.trim())} onClick={() => setCollapsedGroups(previous => previous.includes(group.label) ? previous.filter(label => label !== group.label) : [...previous, group.label])}>{group.label}<ChevronDown aria-hidden className={`size-4 shrink-0 transition-transform ${expanded ? "" : "-rotate-90"}`} /></button>}
            <div id={groupId} className={`flex flex-col gap-1 ${expanded ? "" : "hidden"}`}>
            {group.items.map(item => {
              const Icon = icons[item.icon as keyof typeof icons] ?? FileText;
              return <NavLink key={item.href} href={item.href} exact={item.exact} title={item.label} onNavigate={() => { setQuery(""); setMobileOpen(false); }}><Icon aria-hidden className="size-4 shrink-0" /><span className="company-navigation-label">{item.label}</span></NavLink>;
            })}
            </div>
          </div>
          );
        })}
        {filtered.length === 0 && <p role="status" className="text-muted-foreground px-3 py-2 text-sm">{labels.noModules}</p>}
      </div>
      </div>
    </nav>
  );
}
