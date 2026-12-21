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
      // Lot 13A : liseré de marque décoratif ; le titre porte l'information.
      className="border-border bg-card relative overflow-hidden rounded-xl border py-3 pr-4 pl-5 shadow-xs before:absolute before:inset-y-0 before:left-0 before:w-1 before:bg-[var(--kfg-gold,#b18a3d)]"
    >
      <p id={titleId} className="text-sm font-semibold tracking-tight">
        {title}
      </p>
      <p className="text-muted-foreground mt-0.5 text-sm">{hint}</p>
    </section>
  );
}
