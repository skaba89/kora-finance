"use server";

import { refresh } from "next/cache";

import { actionDictionary, failure, field } from "@/lib/actions/support";
import { api, publicApi } from "@/lib/api/server";
import { LANDING } from "@/lib/landing";
import type { ActionState } from "./state";

const SECTORS = new Set(LANDING.fr.demo.sectors.map(([value]) => value));
const SIZES = new Set(LANDING.fr.demo.sizes.map(([value]) => value));

type Sector = "commerce" | "services" | "industrie" | "mines" | "btp" | "agriculture" | "ong" | "institution" | "cabinet" | "autre";
type Size = "1-9" | "10-49" | "50-249" | "250+";

/** Formulaire public de demande de démonstration (L15b), sans session. */
export async function requestDemoAction(locale: "fr" | "en", _: ActionState, formData: FormData): Promise<ActionState> {
  const text = LANDING[locale].demo;
  const fullName = field(formData, "full_name");
  const company = field(formData, "company");
  const email = field(formData, "email");
  const sector = field(formData, "sector");
  const size = field(formData, "company_size");
  const consent = formData.get("consent") === "on";
  if (!fullName || !company || !email || !SECTORS.has(sector) || !SIZES.has(size) || !consent) {
    return { status: "error", message: text.invalid };
  }
  const optional = (name: string) => field(formData, name) || null;
  const { error, response } = await (await publicApi()).POST("/api/v1/demo-requests", {
    body: {
      full_name: fullName,
      company,
      job_title: optional("job_title"),
      email,
      phone: optional("phone"),
      sector: sector as Sector,
      company_size: size as Size,
      need: optional("need"),
      locale,
      consent,
      // Champ piège transmis tel quel : l'API ignore silencieusement les robots.
      website: field(formData, "website"),
    },
  });
  if (!response.ok) return failure(error);
  return { status: "success", message: text.success };
}

type DemoStatus = "NEW" | "CONTACTED" | "QUALIFIED" | "CLOSED";
const STATUSES = new Set<string>(["NEW", "CONTACTED", "QUALIFIED", "CLOSED"]);

/** Suivi d'une demande par l'administration plateforme (audité par l'API). */
export async function changeDemoStatusAction(requestId: string, _: ActionState, formData: FormData): Promise<ActionState> {
  const status = field(formData, "status");
  const t = await actionDictionary();
  if (!STATUSES.has(status)) return { status: "error", message: t.common.unexpectedError };
  const { response, error } = await (await api()).PUT("/api/v1/platform/demo-requests/{request_id}/status", {
    params: { path: { request_id: requestId } },
    body: { status: status as DemoStatus },
  });
  if (!response.ok) return failure(error);
  refresh();
  return { status: "success", message: t.common.saved };
}
