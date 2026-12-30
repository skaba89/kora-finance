/**
 * Pré-remplissage du formulaire « Nouveau tier » à partir d'une proposition « fiche
 * tiers depuis un texte collé » (7I). Seules les valeurs contrôlées par Kora sont
 * reprises ; une valeur absente laisse le champ vide. Rien n'est créé : la personne
 * vérifie puis enregistre la fiche par le formulaire habituel.
 */

export type PartnerPrefillSource = {
  name: string | null;
  is_client: boolean;
  is_supplier: boolean;
  contact_name: string | null;
  phone: string | null;
  email: string | null;
  address: string | null;
  tax_id: string | null;
  rccm: string | null;
};

export type PartnerPrefill = {
  name: string;
  isClient: boolean;
  isSupplier: boolean;
  contactName: string;
  phone: string;
  email: string;
  address: string;
  taxId: string;
  rccm: string;
};

const text = (value: string | null | undefined, limit: number) => (value ?? "").trim().slice(0, limit);

export function partnerPrefill(source: PartnerPrefillSource): PartnerPrefill {
  return {
    name: text(source.name, 200),
    isClient: source.is_client === true,
    isSupplier: source.is_supplier === true,
    contactName: text(source.contact_name, 120),
    phone: text(source.phone, 30),
    email: text(source.email, 254),
    address: text(source.address, 300),
    taxId: text(source.tax_id, 50),
    rccm: text(source.rccm, 50),
  };
}

/** Lien vers le formulaire pré-rempli de la page Tiers. */
export function partnerPrefillHref(base: string, draftId: string) {
  return `${base}?proposition=${encodeURIComponent(draftId)}#fiche-tiers`;
}
