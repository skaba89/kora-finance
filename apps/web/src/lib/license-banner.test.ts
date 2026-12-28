import { describe, expect, it } from "vitest";

import { en } from "@/lib/i18n/en";
import { fr } from "@/lib/i18n/fr";
import { licenseBannerMessage } from "@/lib/license-banner";

const base = { kind: "trial" as const, last_day: "2027-01-10", days_left: 14, banner: true };

describe("licenseBannerMessage", () => {
  it("rédige l'essai, la fin proche, l'expiration et la suspension", () => {
    expect(licenseBannerMessage({ ...base, status: "trial" }, fr.licenseBanner, "fr")).toBe(
      "Période d'essai : il reste 14 jour(s), jusqu'au 10/01/2027 inclus.",
    );
    expect(
      licenseBannerMessage({ ...base, status: "active", kind: "paid", days_left: 3 }, fr.licenseBanner, "fr"),
    ).toBe("Votre abonnement se termine le 10/01/2027 (il reste 3 jour(s)).");
    expect(
      licenseBannerMessage({ ...base, status: "expired", days_left: -2 }, fr.licenseBanner, "fr"),
    ).toBe("Votre licence a pris fin le 10/01/2027.");
    expect(licenseBannerMessage({ ...base, status: "suspended" }, en.licenseBanner, "en")).toBe(
      "Your licence is suspended.",
    );
  });

  it("n'affiche rien quand le serveur ne le demande pas ou sans licence", () => {
    expect(licenseBannerMessage({ ...base, status: "trial", banner: false }, fr.licenseBanner, "fr")).toBeNull();
    expect(
      licenseBannerMessage(
        { status: "none", kind: null, last_day: null, days_left: null, banner: false },
        fr.licenseBanner,
        "fr",
      ),
    ).toBeNull();
  });
});
