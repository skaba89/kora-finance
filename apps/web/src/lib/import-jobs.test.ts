import { describe, expect, it } from "vitest";

import { failureMessage, type ImportJob, type JobRead, resultAmount, resultCount, waitForJob } from "./import-jobs";

const base: ImportJob = {
  id: "j",
  batch_id: "b",
  kind: "confirm",
  status: "queued",
  created_at: "2026-12-15T10:00:00Z",
  started_at: null,
  finished_at: null,
  result: null,
  error_detail: null,
  error_samples: [],
};

describe("suivi des tâches d'import", () => {
  it("relit jusqu'à la fin de la tâche", async () => {
    const states: ImportJob["status"][] = ["queued", "running", "running", "succeeded"];
    let reads = 0;
    const read = async (): Promise<JobRead> => ({ status: "success", job: { ...base, status: states[reads++] ?? "succeeded" } });
    const result = await waitForJob(read, { sleep: async () => undefined });
    expect(reads).toBe(4);
    expect(result.status === "success" && result.job.status).toBe("succeeded");
  });

  it("s'arrête sur une erreur de lecture ou au délai maximal", async () => {
    const error = await waitForJob(async () => ({ status: "error", message: "Session expirée" }), { sleep: async () => undefined });
    expect(error).toEqual({ status: "error", message: "Session expirée" });
    let clock = 0;
    const late = await waitForJob(async () => ({ status: "success", job: base }), {
      maxMs: 3000,
      pollMs: 1000,
      now: () => clock,
      sleep: async ms => { clock += ms; },
    });
    expect(late.status).toBe("error");
  });

  it("lit les comptes et le motif sans calcul flottant", () => {
    const done = { ...base, status: "succeeded" as const, result: { entries: 2, lines: 4, debit: "4500000", credit: "4500000" } };
    expect(resultCount(done, "entries")).toBe(2);
    expect(resultAmount(done, "debit")).toBe("4500000");
    expect(resultAmount({ ...done, result: { debit: 1.5 } }, "debit")).toBe("0");
    const failed = { ...base, status: "failed" as const, error_detail: "Anomalies.", error_samples: ["ligne 2 : x", "ligne 3 : y"] };
    expect(failureMessage(failed, "Échec")).toBe("Anomalies. ligne 2 : x ; ligne 3 : y");
    expect(failureMessage({ ...base, status: "failed" }, "Échec")).toBe("Échec");
  });
});
