import { ActionForm } from "@/components/forms/action-form";
import { requestDemoAction } from "@/lib/actions/prospects";
import type { LandingContent } from "@/lib/landing";

const INPUT =
  "min-h-11 w-full rounded-xl border border-slate-300 bg-white px-3 text-base text-slate-950 focus-visible:border-[#0b2a55] focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-[#0b2a55] dark:border-slate-600 dark:bg-slate-900 dark:text-white dark:focus-visible:outline-amber-300";

function Label({ htmlFor, children, optional }: { htmlFor: string; children: string; optional?: string }) {
  return (
    <label htmlFor={htmlFor} className="text-sm font-medium text-slate-800 dark:text-slate-200">
      {children}
      {optional ? <span className="font-normal text-slate-500 dark:text-slate-400"> ({optional})</span> : null}
    </label>
  );
}

/** Formulaire de demande de démonstration (L15b) : fonctionne sans JavaScript. */
export function DemoForm({ content, locale }: { content: LandingContent; locale: "fr" | "en" }) {
  const d = content.demo;
  return (
    <ActionForm action={requestDemoAction.bind(null, locale)} submitLabel={d.submit} pendingLabel={d.pending} resetOnSuccess>
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="grid gap-1.5">
          <Label htmlFor="demo-full-name">{d.fullName}</Label>
          <input id="demo-full-name" name="full_name" required maxLength={120} autoComplete="name" className={INPUT} />
        </div>
        <div className="grid gap-1.5">
          <Label htmlFor="demo-company">{d.company}</Label>
          <input id="demo-company" name="company" required maxLength={160} autoComplete="organization" className={INPUT} />
        </div>
        <div className="grid gap-1.5">
          <Label htmlFor="demo-job" optional={d.optional}>{d.jobTitle}</Label>
          <input id="demo-job" name="job_title" maxLength={120} autoComplete="organization-title" className={INPUT} />
        </div>
        <div className="grid gap-1.5">
          <Label htmlFor="demo-email">{d.email}</Label>
          <input id="demo-email" name="email" type="email" required maxLength={254} autoComplete="email" className={INPUT} />
        </div>
        <div className="grid gap-1.5">
          <Label htmlFor="demo-phone" optional={d.optional}>{d.phone}</Label>
          <input id="demo-phone" name="phone" type="tel" maxLength={32} pattern="[0-9+()\s.\-]*" autoComplete="tel" className={INPUT} />
        </div>
        <div className="grid gap-1.5">
          <Label htmlFor="demo-sector">{d.sector}</Label>
          <select id="demo-sector" name="sector" required defaultValue="" className={INPUT}>
            <option value="" disabled>—</option>
            {d.sectors.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </div>
        <div className="grid gap-1.5">
          <Label htmlFor="demo-size">{d.size}</Label>
          <select id="demo-size" name="company_size" required defaultValue="" className={INPUT}>
            <option value="" disabled>—</option>
            {d.sizes.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </div>
        <div className="grid gap-1.5 sm:col-span-2">
          <Label htmlFor="demo-need" optional={d.optional}>{d.need}</Label>
          <textarea id="demo-need" name="need" rows={4} maxLength={2000} aria-describedby="demo-need-hint" className={`${INPUT} py-2`} />
          <p id="demo-need-hint" className="text-xs text-slate-500 dark:text-slate-400">{d.needHint}</p>
        </div>
        {/* Champ piège : hors écran et hors tabulation, ignoré par les lecteurs d'écran. */}
        <div aria-hidden="true" className="absolute -left-[9999px] h-px w-px overflow-hidden">
          <label htmlFor="demo-website">Website</label>
          <input id="demo-website" name="website" tabIndex={-1} autoComplete="off" />
        </div>
        <label className="flex items-start gap-3 text-sm text-slate-700 sm:col-span-2 dark:text-slate-300">
          <input name="consent" type="checkbox" required className="mt-1 size-5 shrink-0 accent-[#0b2a55] dark:accent-amber-300" />
          <span>{d.consent}</span>
        </label>
      </div>
    </ActionForm>
  );
}
