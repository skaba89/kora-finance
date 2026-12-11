import type { CockpitProfileId } from "@/lib/cockpit";
import { cockpitProfileLabel } from "@/lib/cockpit";

/** Bandeau de profil du cockpit : présentation pure, sans donnée financière. */
export function CockpitBanner({ profile, english }: { profile: CockpitProfileId; english: boolean }) {
  if (profile === "vide") return null;
  const { title, hint } = cockpitProfileLabel(profile, english);
  return (
    <div
      data-cockpit-profile={profile}
      role="status"
      className="border-border bg-muted/40 rounded-xl border px-4 py-3"
    >
      <p className="text-sm font-semibold tracking-tight">{title}</p>
      <p className="text-muted-foreground mt-0.5 text-sm">{hint}</p>
    </div>
  );
}
