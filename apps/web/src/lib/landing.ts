/**
 * Contenu de la page publique (L15). Règle : n'annoncer comme « disponible » que ce
 * qui est livré et utilisable dans le produit ; le reste est « en préparation ».
 * Aucun chiffre client, témoignage, certification, taux de disponibilité ni prix
 * définitif : les tarifs restent « sur devis » tant que DSIG ne les a pas validés.
 */
import type { Locale } from "@/lib/i18n/config";

export type ModuleStatus = "available" | "planned";

export type LandingModule = {
  id: string;
  status: ModuleStatus;
  title: string;
  body: string;
};

export type Offer = {
  id: string;
  name: string;
  audience: string;
  /** Prix public validé par DSIG ; null = « sur devis ». */
  price: string | null;
};

export type LandingContent = {
  meta: { title: string; description: string };
  nav: {
    product: string;
    modules: string;
    guinea: string;
    security: string;
    pricing: string;
    faq: string;
    login: string;
    signup: string;
    menu: string;
  };
  hero: {
    eyebrow: string;
    title: string;
    subtitle: string;
    secondary: string;
    points: string[];
    illustrationLabel: string;
    illustrationNotice: string;
  };
  proof: { title: string; items: { title: string; body: string }[] };
  modules: { title: string; subtitle: string; available: string; planned: string; items: LandingModule[] };
  audiences: { title: string; items: { title: string; body: string }[] };
  guinea: { title: string; subtitle: string; items: { title: string; body: string }[] };
  security: { title: string; subtitle: string; items: { title: string; body: string }[]; notice: string };
  pricing: { title: string; subtitle: string; onQuote: string; cta: string; notice: string; offers: Offer[] };
  faq: { title: string; items: { question: string; answer: string }[] };
  finalCta: { title: string; body: string; primary: string };
  demo: {
    title: string;
    subtitle: string;
    cta: string;
    fullName: string;
    company: string;
    jobTitle: string;
    email: string;
    phone: string;
    sector: string;
    size: string;
    need: string;
    needHint: string;
    consent: string;
    submit: string;
    pending: string;
    success: string;
    invalid: string;
    optional: string;
    sectors: [string, string][];
    sizes: [string, string][];
  };
  footer: { about: string; publisher: string; product: string; account: string; rights: string };
  mockup: {
    company: string;
    period: string;
    cash: string;
    revenue: string;
    result: string;
    receivables: string;
    chart: string;
    entries: string;
    rows: [string, string][];
  };
};

const fr: LandingContent = {
  meta: {
    title: "Kora Finance — Pilotez vos finances. Accélérez votre croissance.",
    description:
      "Plateforme de gestion financière et comptable SYSCOHADA en francs guinéens pour les PME, commerçants et cabinets comptables en Guinée. Comptabilité, facturation, trésorerie et budgets.",
  },
  nav: {
    product: "Produit",
    modules: "Fonctionnalités",
    guinea: "Conçu pour la Guinée",
    security: "Sécurité",
    pricing: "Offres",
    faq: "FAQ",
    login: "Connexion",
    signup: "Créer un compte",
    menu: "Navigation principale",
  },
  hero: {
    eyebrow: "Gestion financière et comptable · Guinée",
    title: "Pilotez vos finances. Accélérez votre croissance.",
    subtitle:
      "Kora Finance, la plateforme de gestion financière et comptable conçue pour les entreprises africaines : comptabilité SYSCOHADA, facturation, trésorerie et pilotage, en francs guinéens.",
    secondary: "Découvrir la plateforme",
    points: [
      "Comptabilité et finance centralisées",
      "Pensé pour le contexte guinéen",
      "Plusieurs dossiers, un seul compte",
    ],
    illustrationLabel: "Illustration du tableau de bord Kora Finance",
    illustrationNotice: "Illustration — données fictives",
  },
  proof: {
    title: "Ce que Kora Finance fait aujourd'hui",
    items: [
      { title: "Plan SYSCOHADA révisé", body: "Plan comptable préchargé, journaux par défaut, états financiers et TFT." },
      { title: "Francs guinéens", body: "Montants exacts en GNF, sans décimale ni arrondi flottant." },
      { title: "Dossiers isolés", body: "Chaque entreprise est cloisonnée dans l'application et dans la base de données." },
      { title: "Téléphone et ordinateur", body: "Interface responsive en français et en anglais, saisie possible hors connexion." },
    ],
  },
  modules: {
    title: "Les fonctionnalités",
    subtitle: "Les modules marqués « Disponible » sont utilisables aujourd'hui. Les autres sont en préparation et ne sont pas encore commercialisés.",
    available: "Disponible",
    planned: "En préparation",
    items: [
      { id: "comptabilite", status: "available", title: "Comptabilité générale", body: "Saisie libre ou guidée, validation numérotée sans trou, lettrage, clôture et à-nouveaux." },
      { id: "etats", status: "available", title: "États financiers et exports", body: "Balance, grand livre, bilan, compte de résultat et TFT, exportables en PDF et Excel." },
      { id: "ventes", status: "available", title: "Facturation et ventes", body: "Devis, factures et avoirs, envoi du PDF, règlements, relances et balance âgée." },
      { id: "achats", status: "available", title: "Achats et dépenses", body: "Factures fournisseurs, décaissements, échéancier et comptabilisation." },
      { id: "tresorerie", status: "available", title: "Trésorerie et rapprochement", body: "Banques, caisse et Mobile Money par import de relevés, rapprochement assisté." },
      { id: "previsions", status: "available", title: "Prévisions de trésorerie", body: "Projections à 30, 60 et 90 jours, scénarios prudent, neutre et optimiste." },
      { id: "budgets", status: "available", title: "Suivi budgétaire", body: "Budgets annuels par compte de charges comparés au réalisé, export PDF et Excel." },
      { id: "cabinets", status: "available", title: "Espace cabinet comptable", body: "Portefeuille de dossiers clients, collaborateurs et affectations par dossier." },
      { id: "hors-connexion", status: "available", title: "Saisie hors connexion", body: "Saisies chiffrées sur l'appareil, synchronisées en brouillons au retour du réseau." },
      { id: "immobilisations", status: "available", title: "Immobilisations", body: "Registre, échéanciers d'amortissement linéaire et exports PDF/Excel, sur activation." },
      { id: "analytique", status: "available", title: "Comptabilité analytique", body: "Centres de coûts, ventilation exacte des charges et produits, totaux par centre, sur activation." },
      { id: "paie", status: "planned", title: "Paie guinéenne", body: "Bulletins et déclarations, après validation des barèmes officiels." },
      { id: "paiements", status: "planned", title: "Paiements Mobile Money", body: "Encaissements directs, sous réserve d'accords avec les opérateurs." },
      { id: "ia", status: "planned", title: "Kora AI", body: "Assistant financier, sans validation comptable automatique." },
    ],
  },
  audiences: {
    title: "Pour qui ?",
    items: [
      { title: "TPE et commerçants", body: "Facturer, encaisser et suivre sa caisse simplement, y compris depuis un téléphone." },
      { title: "PME", body: "Tenir une comptabilité complète, piloter la trésorerie et suivre les budgets." },
      { title: "Cabinets comptables", body: "Gérer un portefeuille de dossiers et répartir le travail entre collaborateurs." },
      { title: "Groupes et organisations", body: "Plusieurs dossiers séparés sous un même compte, avec des rôles par dossier." },
    ],
  },
  guinea: {
    title: "Conçu pour la Guinée et l'Afrique",
    subtitle: "Les réalités locales sont prises en compte dès la conception, pas ajoutées après coup.",
    items: [
      { title: "SYSCOHADA révisé", body: "Référentiel comptable de l'espace OHADA ; les paramétrages restent à valider avec votre expert-comptable." },
      { title: "Franc guinéen", body: "Le GNF est géré sans décimale, du formulaire jusqu'aux exports." },
      { title: "Réseau intermittent", body: "La saisie continue hors connexion ; rien n'est validé sans le serveur." },
      { title: "Mobile Money", body: "Import des relevés et rapprochement ; aucune connexion directe aux opérateurs à ce jour." },
    ],
  },
  security: {
    title: "Sécurité et confidentialité",
    subtitle: "Des mécanismes en place dans le produit, vérifiés par des tests automatisés.",
    items: [
      { title: "Cloisonnement des entreprises", body: "Filtrage applicatif et politiques de sécurité au niveau des lignes PostgreSQL." },
      { title: "Contrôle des accès", body: "Rôles par dossier : dirigeant, comptable, lecteur, cabinet." },
      { title: "Double authentification", body: "Codes TOTP et codes de secours, sessions en cookies protégés." },
      { title: "Pièces chiffrées", body: "Justificatifs chiffrés en AES-256-GCM avant stockage, empreinte vérifiée à chaque lecture." },
      { title: "Journal d'audit", body: "Actions sensibles et exports tracés dans un journal chaîné." },
      { title: "Sauvegardes", body: "Sauvegardes chiffrées, relues après écriture et restaurations testées." },
    ],
    notice: "Kora Finance ne revendique aucune certification (ISO 27001, SOC 2…) à ce jour.",
  },
  pricing: {
    title: "Offres",
    subtitle: "Des formules adaptées à chaque taille d'organisation.",
    onQuote: "Sur devis",
    cta: "Nous contacter",
    notice: "Tarifs et plafonds en cours de validation : chaque offre est établie sur devis.",
    offers: [
      { id: "essentiel", name: "Essentiel", audience: "TPE et commerçants", price: null },
      { id: "pme-pro", name: "PME Pro", audience: "PME structurées", price: null },
      { id: "entreprise", name: "Entreprise", audience: "Groupes et organisations multi-dossiers", price: null },
      { id: "cabinet", name: "Cabinet comptable", audience: "Cabinets et leurs clients", price: null },
    ],
  },
  faq: {
    title: "Questions fréquentes",
    items: [
      { question: "Kora Finance est-il conforme au SYSCOHADA ?", answer: "Kora Finance est construit sur le plan comptable SYSCOHADA révisé et produit bilan, compte de résultat et TFT. Les paramétrages (affectation des comptes, journaux) sont documentés et doivent être validés par votre expert-comptable : nous n'annonçons pas de certification." },
      { question: "Puis-je travailler sans connexion Internet ?", answer: "Oui pour la saisie : les écritures sont enregistrées chiffrées sur l'appareil puis envoyées en brouillons au retour du réseau. La validation comptable se fait toujours en ligne." },
      { question: "Comment mes données sont-elles protégées ?", answer: "Chaque dossier est cloisonné dans l'application et dans la base de données, l'accès dépend du rôle, la double authentification est disponible et les pièces sont chiffrées." },
      { question: "Puis-je importer mes données existantes ?", answer: "Des imports CSV, Excel et FEC existent pour les écritures ; l'assistant de migration complet (Sage, Odoo…) est en préparation." },
      { question: "Kora Finance gère-t-il plusieurs entreprises ?", answer: "Oui : un même compte peut accéder à plusieurs dossiers, chacun avec ses propres rôles. Les cabinets disposent d'un portefeuille de dossiers." },
      { question: "Fonctionne-t-il sur téléphone ?", answer: "Oui, l'interface s'adapte aux téléphones et peut être installée comme application depuis le navigateur." },
      { question: "Quels sont les tarifs ?", answer: "Les offres sont aujourd'hui établies sur devis, selon la taille de l'organisation et les modules utilisés." },
      { question: "Le paiement Mobile Money est-il intégré ?", answer: "Pas encore : les relevés Mobile Money s'importent et se rapprochent, mais aucun encaissement direct n'est proposé sans accord avec les opérateurs." },
    ],
  },
  finalCta: {
    title: "Prêt à structurer vos finances ?",
    body: "Créez votre compte, puis votre premier dossier : le plan comptable et les journaux sont prêts.",
    primary: "Créer un compte",
  },
  demo: {
    title: "Demander une démonstration",
    subtitle: "Présentez-nous votre activité : l'équipe DSIG Consulting vous recontacte pour une démonstration adaptée.",
    cta: "Demander une démonstration",
    fullName: "Nom et prénom",
    company: "Entreprise",
    jobTitle: "Fonction",
    email: "Adresse email",
    phone: "Téléphone",
    sector: "Secteur d'activité",
    size: "Taille de l'entreprise",
    need: "Votre besoin",
    needHint: "Facultatif, 2000 caractères au plus.",
    consent: "J'accepte que DSIG Consulting utilise ces informations pour me recontacter au sujet de Kora Finance.",
    submit: "Envoyer la demande",
    pending: "Envoi…",
    success: "Merci, votre demande a bien été reçue. Nous vous recontacterons rapidement.",
    invalid: "Vérifiez les champs obligatoires et cochez la case de consentement.",
    optional: "facultatif",
    sectors: [
      ["commerce", "Commerce et distribution"],
      ["services", "Services"],
      ["industrie", "Industrie"],
      ["mines", "Mines"],
      ["btp", "BTP"],
      ["agriculture", "Agriculture"],
      ["ong", "ONG"],
      ["institution", "Institution"],
      ["cabinet", "Cabinet comptable"],
      ["autre", "Autre"],
    ],
    sizes: [
      ["1-9", "1 à 9 personnes"],
      ["10-49", "10 à 49 personnes"],
      ["50-249", "50 à 249 personnes"],
      ["250+", "250 personnes et plus"],
    ],
  },
  footer: {
    about: "Plateforme de gestion financière et comptable pour les entreprises guinéennes et africaines.",
    publisher: "Édité par DSIG Consulting — DataSphere Innovation Guinée.",
    product: "Produit",
    account: "Accès",
    rights: "Tous droits réservés.",
  },
  mockup: {
    company: "Entreprise fictive SARL",
    period: "Exercice 2026",
    cash: "Trésorerie",
    revenue: "Chiffre d'affaires",
    result: "Résultat provisoire",
    receivables: "Créances clients",
    chart: "Trésorerie sur 6 mois",
    entries: "Dernières écritures",
    rows: [
      ["VT-0142 · Facture client", "12 500 000"],
      ["MM-0087 · Encaissement Mobile Money", "3 200 000"],
      ["AC-0063 · Achat fournitures", "-1 850 000"],
    ],
  },
};

const en: LandingContent = {
  meta: {
    title: "Kora Finance — Manage your finances. Accelerate your growth.",
    description:
      "Financial and accounting platform built on SYSCOHADA and the Guinean franc for SMEs, merchants and accounting firms in Guinea. Accounting, invoicing, cash management and budgets.",
  },
  nav: {
    product: "Product",
    modules: "Features",
    guinea: "Built for Guinea",
    security: "Security",
    pricing: "Plans",
    faq: "FAQ",
    login: "Sign in",
    signup: "Create an account",
    menu: "Main navigation",
  },
  hero: {
    eyebrow: "Financial management and accounting · Guinea",
    title: "Manage your finances. Accelerate your growth.",
    subtitle:
      "Kora Finance is the financial management and accounting platform built for African businesses: SYSCOHADA accounting, invoicing, cash management and reporting, in Guinean francs.",
    secondary: "Explore the platform",
    points: [
      "Accounting and finance in one place",
      "Designed for the Guinean context",
      "Several companies, one account",
    ],
    illustrationLabel: "Illustration of the Kora Finance dashboard",
    illustrationNotice: "Illustration — sample data",
  },
  proof: {
    title: "What Kora Finance does today",
    items: [
      { title: "Revised SYSCOHADA chart", body: "Preloaded chart of accounts, default journals, financial statements and cash flow statement." },
      { title: "Guinean francs", body: "Exact GNF amounts, no decimals and no floating-point rounding." },
      { title: "Isolated companies", body: "Each company is separated in the application and in the database." },
      { title: "Phone and desktop", body: "Responsive interface in French and English, with offline data entry." },
    ],
  },
  modules: {
    title: "Features",
    subtitle: "Modules marked “Available” can be used today. The others are in preparation and not yet offered.",
    available: "Available",
    planned: "In preparation",
    items: [
      { id: "comptabilite", status: "available", title: "General accounting", body: "Free or guided entry, gapless numbered posting, matching, closing and opening balances." },
      { id: "etats", status: "available", title: "Financial statements and exports", body: "Trial balance, ledger, balance sheet, income statement and cash flows, in PDF and Excel." },
      { id: "ventes", status: "available", title: "Invoicing and sales", body: "Quotes, invoices and credit notes, PDF sending, payments, reminders and aging." },
      { id: "achats", status: "available", title: "Purchases and expenses", body: "Supplier invoices, disbursements, schedule and posting." },
      { id: "tresorerie", status: "available", title: "Cash and reconciliation", body: "Banks, cash and Mobile Money through statement imports, assisted reconciliation." },
      { id: "previsions", status: "available", title: "Cash forecasts", body: "30, 60 and 90-day projections with cautious, neutral and optimistic scenarios." },
      { id: "budgets", status: "available", title: "Budget monitoring", body: "Annual budgets per expense account against actuals, PDF and Excel export." },
      { id: "cabinets", status: "available", title: "Accounting firm workspace", body: "Client portfolio, team members and per-company assignments." },
      { id: "hors-connexion", status: "available", title: "Offline entry", body: "Encrypted entries on the device, synced as drafts when the network returns." },
      { id: "immobilisations", status: "available", title: "Fixed assets", body: "Register, straight-line depreciation schedules and PDF/Excel exports, on activation." },
      { id: "analytique", status: "available", title: "Cost accounting", body: "Cost centres, exact allocation of expenses and income, totals by centre, on activation." },
      { id: "paie", status: "planned", title: "Guinean payroll", body: "Payslips and returns, once official scales are validated." },
      { id: "paiements", status: "planned", title: "Mobile Money payments", body: "Direct collection, subject to agreements with operators." },
      { id: "ia", status: "planned", title: "Kora AI", body: "Financial assistant, with no automatic accounting validation." },
    ],
  },
  audiences: {
    title: "Who is it for?",
    items: [
      { title: "Small businesses and merchants", body: "Invoice, collect and track cash simply, including from a phone." },
      { title: "SMEs", body: "Keep full accounts, manage cash and monitor budgets." },
      { title: "Accounting firms", body: "Manage a client portfolio and share work across the team." },
      { title: "Groups and organisations", body: "Several separate companies under one account, with roles per company." },
    ],
  },
  guinea: {
    title: "Built for Guinea and Africa",
    subtitle: "Local realities are part of the design, not an afterthought.",
    items: [
      { title: "Revised SYSCOHADA", body: "The OHADA accounting framework; settings remain to be validated with your accountant." },
      { title: "Guinean franc", body: "GNF is handled without decimals, from forms to exports." },
      { title: "Intermittent network", body: "Data entry continues offline; nothing is posted without the server." },
      { title: "Mobile Money", body: "Statement import and reconciliation; no direct operator connection yet." },
    ],
  },
  security: {
    title: "Security and privacy",
    subtitle: "Mechanisms in place in the product, verified by automated tests.",
    items: [
      { title: "Company isolation", body: "Application filtering and PostgreSQL row-level security policies." },
      { title: "Access control", body: "Roles per company: owner, accountant, reader, firm." },
      { title: "Two-factor authentication", body: "TOTP codes and recovery codes, sessions in protected cookies." },
      { title: "Encrypted documents", body: "Attachments encrypted with AES-256-GCM before storage, hash checked on every read." },
      { title: "Audit trail", body: "Sensitive actions and exports recorded in a chained log." },
      { title: "Backups", body: "Encrypted backups, read back after writing, with tested restores." },
    ],
    notice: "Kora Finance does not claim any certification (ISO 27001, SOC 2…) at this time.",
  },
  pricing: {
    title: "Plans",
    subtitle: "Plans for every size of organisation.",
    onQuote: "On quote",
    cta: "Contact us",
    notice: "Prices and limits are being validated: every plan is quoted individually.",
    offers: [
      { id: "essentiel", name: "Essential", audience: "Small businesses and merchants", price: null },
      { id: "pme-pro", name: "SME Pro", audience: "Structured SMEs", price: null },
      { id: "entreprise", name: "Enterprise", audience: "Groups and multi-company organisations", price: null },
      { id: "cabinet", name: "Accounting firm", audience: "Firms and their clients", price: null },
    ],
  },
  faq: {
    title: "Frequently asked questions",
    items: [
      { question: "Is Kora Finance SYSCOHADA compliant?", answer: "Kora Finance is built on the revised SYSCOHADA chart of accounts and produces the balance sheet, income statement and cash flow statement. Its settings (account mapping, journals) are documented and should be validated by your accountant: we do not claim any certification." },
      { question: "Can I work without an Internet connection?", answer: "Yes for data entry: entries are stored encrypted on the device and sent as drafts when the network returns. Posting always happens online." },
      { question: "How is my data protected?", answer: "Each company is isolated in the application and in the database, access depends on roles, two-factor authentication is available and attachments are encrypted." },
      { question: "Can I import my existing data?", answer: "CSV, Excel and FEC imports exist for entries; a full migration assistant (Sage, Odoo…) is in preparation." },
      { question: "Does Kora Finance handle several companies?", answer: "Yes: one account can access several companies, each with its own roles. Firms have a client portfolio." },
      { question: "Does it work on a phone?", answer: "Yes, the interface adapts to phones and can be installed as an app from the browser." },
      { question: "How much does it cost?", answer: "Plans are currently quoted individually, depending on the organisation size and the modules used." },
      { question: "Is Mobile Money payment integrated?", answer: "Not yet: Mobile Money statements can be imported and reconciled, but no direct collection is offered without operator agreements." },
    ],
  },
  finalCta: {
    title: "Ready to organise your finances?",
    body: "Create your account, then your first company: the chart of accounts and journals are ready.",
    primary: "Create an account",
  },
  demo: {
    title: "Request a demo",
    subtitle: "Tell us about your business: the DSIG Consulting team will contact you for a tailored demo.",
    cta: "Request a demo",
    fullName: "Full name",
    company: "Company",
    jobTitle: "Job title",
    email: "Email address",
    phone: "Phone",
    sector: "Industry",
    size: "Company size",
    need: "Your needs",
    needHint: "Optional, 2,000 characters at most.",
    consent: "I agree that DSIG Consulting may use this information to contact me about Kora Finance.",
    submit: "Send request",
    pending: "Sending…",
    success: "Thank you, your request has been received. We will contact you shortly.",
    invalid: "Check the required fields and tick the consent box.",
    optional: "optional",
    sectors: [
      ["commerce", "Retail and distribution"],
      ["services", "Services"],
      ["industrie", "Manufacturing"],
      ["mines", "Mining"],
      ["btp", "Construction"],
      ["agriculture", "Agriculture"],
      ["ong", "NGO"],
      ["institution", "Public institution"],
      ["cabinet", "Accounting firm"],
      ["autre", "Other"],
    ],
    sizes: [
      ["1-9", "1 to 9 people"],
      ["10-49", "10 to 49 people"],
      ["50-249", "50 to 249 people"],
      ["250+", "250 people or more"],
    ],
  },
  footer: {
    about: "Financial management and accounting platform for Guinean and African businesses.",
    publisher: "Published by DSIG Consulting — DataSphere Innovation Guinée.",
    product: "Product",
    account: "Access",
    rights: "All rights reserved.",
  },
  mockup: {
    company: "Sample Company SARL",
    period: "Fiscal year 2026",
    cash: "Cash",
    revenue: "Revenue",
    result: "Provisional result",
    receivables: "Receivables",
    chart: "Cash over 6 months",
    entries: "Latest entries",
    rows: [
      ["VT-0142 · Customer invoice", "12,500,000"],
      ["MM-0087 · Mobile Money receipt", "3,200,000"],
      ["AC-0063 · Supplies purchase", "-1,850,000"],
    ],
  },
};

export const LANDING: Record<Locale, LandingContent> = { fr, en };

/** URL publique de production (lue à l'exécution, jamais figée au build). */
export function publicBaseUrl(): URL | null {
  const raw = process.env.KORA_PUBLIC_URL;
  if (!raw) return null;
  try {
    return new URL(raw);
  } catch {
    return null;
  }
}
