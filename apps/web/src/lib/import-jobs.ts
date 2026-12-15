import type { components } from "@/lib/api/schema";

/** Tâches de fond des imports (lot L2) : suivi côté navigateur, sans calcul local. */
export type ImportJob = components["schemas"]["ImportJobOut"];
export type JobRead = { status: "success"; job: ImportJob } | { status: "error"; message: string };

export const JOB_POLL_MS = 1000;
/** Au-delà de la limite du worker (20 min) : la tâche est réputée perdue côté API. */
export const JOB_WAIT_MS = 25 * 60 * 1000;

export function isFinished(job: ImportJob): boolean {
  return job.status === "succeeded" || job.status === "failed";
}

/**
 * Relit l'état de la tâche jusqu'à sa fin. Une erreur de lecture (réseau, session)
 * interrompt le suivi : la tâche continue côté serveur et reste consultable.
 */
export async function waitForJob(
  read: () => Promise<JobRead>,
  options: { pollMs?: number; maxMs?: number; sleep?: (ms: number) => Promise<void>; now?: () => number } = {},
): Promise<JobRead> {
  const pollMs = options.pollMs ?? JOB_POLL_MS;
  const maxMs = options.maxMs ?? JOB_WAIT_MS;
  const sleep = options.sleep ?? ((ms: number) => new Promise<void>(resolve => setTimeout(resolve, ms)));
  const now = options.now ?? (() => Date.now());
  const deadline = now() + maxMs;
  for (;;) {
    const result = await read();
    if (result.status === "error" || isFinished(result.job)) return result;
    if (now() >= deadline) {
      return { status: "error", message: "Le traitement prend plus de temps que prévu. Rechargez la page plus tard." };
    }
    await sleep(pollMs);
  }
}

/** Montant du résultat (chaîne de chiffres) ; « 0 » si absent. */
export function resultAmount(job: ImportJob, key: "debit" | "credit"): string {
  const value = job.result?.[key];
  return typeof value === "string" && /^-?\d+$/.test(value) ? value : "0";
}

export function resultCount(job: ImportJob, key: "entries" | "lines"): number {
  const value = job.result?.[key];
  return typeof value === "number" && Number.isInteger(value) ? value : 0;
}

/** Motif d'échec affichable : détail de l'API puis exemples éventuels. */
export function failureMessage(job: ImportJob, fallback: string): string {
  const detail = job.error_detail ?? fallback;
  return job.error_samples.length > 0 ? `${detail} ${job.error_samples.join(" ; ")}` : detail;
}
