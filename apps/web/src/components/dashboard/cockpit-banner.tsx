import type { CockpitProfileId } from "@/lib/cockpit";
import { cockpitProfileLabel } from "@/lib/cockpit";

/** Bandeau de profil du cockpit : présentation pure, sans donnée financière. */
export function CockpitBanner({ profile, english }: { profile: CockpitProfileId; english: boolean }) {
  if (profile === "vide") return null;
  const { title, hint } = cockpitProfileLabel(profile, english);
  const titleId = `cockpit-profil-${profile}`;
  return (
    <section
      data-cockpit-profile={profile}
      role="region"
      aria-labelledby={titleId}
      className="border-border bg-muted/40 rounded-xl border px-4 py-3"
    >
      <p id={titleId} className="text-sm font-semibold tracking-tight">
        {title}
      </p>
      <p className="text-muted-foreground mt-0.5 text-sm">{hint}</p>
    </section>
  );
}
