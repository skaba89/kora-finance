import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { components } from "@/lib/api/schema";
import { fr } from "@/lib/i18n/fr";
import type { ImportJob } from "@/lib/import-jobs";
import { ImportPrecheck } from "./import-precheck";

type Report = components["schemas"]["ImportReportOut"];
const t = fr.imports;

function job(kind: ImportJob["kind"], status: ImportJob["status"], extra: Partial<ImportJob> = {}): ImportJob {
  return {
    id: `job-${kind}`,
    batch_id: "b1",
    kind,
    status,
    created_at: "2027-03-01T10:00:00Z",
    started_at: "2027-03-01T10:00:01Z",
    finished_at: "2027-03-01T10:00:05Z",
    error_detail: null,
    error_samples: [],
    result: {},
    ...extra,
  } as ImportJob;
}

const report = (valid: boolean, issueCount = 0): Report => ({
  valid,
  rows: 120,
  entries: 40,
  debit: "9007199254740993",
  credit: "9007199254740993",
  issue_count: issueCount,
  issues: Array.from({ length: Math.min(issueCount, 2) }, (_, index) => ({ code: "account_unknown", row: index + 2 })),
});

function setup(options: { report?: Report; canPost?: boolean; precheckJob?: ImportJob } = {}) {
  const deps = {
    action: vi.fn(async () => ({
      status: "started" as const,
      batchId: "b1",
      jobId: "job-precheck",
      expiresAt: "2027-03-02T10:00:00Z",
    })),
    readJob: vi.fn(async (_: string, jobId: string) => ({
      status: "success" as const,
      job:
        jobId === "job-precheck"
          ? (options.precheckJob ?? job("precheck", "succeeded"))
          : job(jobId === "job-post" ? "post" : "confirm", "succeeded", {
              result: { entries: 40, lines: 120, debit: "500", credit: "500" },
            }),
    })),
    readReport: vi.fn(async () => ({ status: "success" as const, report: options.report ?? report(true) })),
    startJob: vi.fn(async (_: string, kind: "confirm" | "post") => ({ status: "success" as const, job: job(kind, "queued") })),
    loadMore: vi.fn(async () => ({
      status: "success" as const,
      issues: [{ code: "unbalanced", row: 9 }],
      total: 3,
      offset: 2,
    })),
    cancel: vi.fn(async () => ({
      status: "success" as const,
      cancellation: { cancelled_at: "2027-03-01T11:00:00Z", entries_removed: 0, lines_removed: 0 },
    })),
  };
  render(
    <ImportPrecheck
      {...(deps as unknown as Parameters<typeof ImportPrecheck>[0])}
      companyId="c1"
      canPost={options.canPost ?? true}
      labels={t}
      locale="fr"
    />,
  );
  return deps;
}

/** Envoi du formulaire de dépôt. jsdom ne sait pas renseigner un champ fichier obligatoire :
 * on déclenche l'envoi sur le formulaire, l'action (simulée) ne lit pas le fichier. */
async function depositFile() {
  const form = screen.getByRole("button", { name: t.check }).closest("form")!;
  await act(async () => {
    fireEvent.submit(form);
  });
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("import standard : précontrôle suivi dans le navigateur (L2)", () => {
  it("dépôt puis rapport : montants exacts, aucune écriture créée", async () => {
    const deps = setup();
    await depositFile();
    expect(await screen.findByRole("heading", { name: t.valid })).toBeInTheDocument();
    expect(deps.readJob).toHaveBeenCalledWith("b1", "job-precheck");
    expect(deps.readReport).toHaveBeenCalledWith("b1");
    const region = screen.getByRole("region", { name: t.issues });
    expect(region).toHaveTextContent(/9\s007\s199\s254\s740\s993/);
    expect(region).toHaveTextContent("120");
  });

  it("fichier de plus de 10 Mo signalé par le navigateur avant tout envoi", () => {
    const deps = setup();
    const input = document.querySelector('input[type="file"]') as HTMLInputElement;
    fireEvent.change(input, { target: { files: [new File([new Uint8Array(10 * 1024 * 1024 + 1)], "gros.csv")] } });
    expect(input.validity.customError).toBe(true);
    expect(input.validationMessage).toBe(t.tooLarge);
    fireEvent.change(input, { target: { files: [new File(["a"], "petit.csv")] } });
    // jsdom tient le champ pour vide (valueMissing) : on vérifie seulement que l'erreur propre est levée.
    expect(input.validity.customError).toBe(false);
    expect(deps.action).not.toHaveBeenCalled();
  });

  it("précontrôle échoué dans le worker : motif et exemples affichés", async () => {
    setup({ precheckJob: job("precheck", "failed", { error_detail: "Fichier illisible.", error_samples: ["ligne 3"] }) });
    await depositFile();
    expect(await screen.findByRole("alert")).toHaveTextContent("Fichier illisible. ligne 3");
  });

  it("anomalies : page suivante chargée à la suite, sans comptabilisation proposée", async () => {
    const deps = setup({ report: report(false, 3) });
    await depositFile();
    expect(await screen.findByRole("heading", { name: t.invalid })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: t.confirm })).toBeNull();
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: `${t.moreIssues} (1)` }));
    });
    expect(deps.loadMore).toHaveBeenCalledWith("b1", 2);
    await waitFor(() => expect(screen.queryByRole("button", { name: /Afficher plus/ })).toBeNull());
  });

  it("comptabilisation en brouillons puis validation après confirmation explicite", async () => {
    const deps = setup();
    await depositFile();
    await act(async () => {
      fireEvent.click(await screen.findByRole("button", { name: t.confirm }));
    });
    expect(await screen.findByRole("heading", { name: t.confirmedTitle })).toBeInTheDocument();
    expect(deps.startJob).toHaveBeenCalledWith("b1", "confirm");

    const confirm = vi.spyOn(window, "confirm").mockReturnValueOnce(false);
    fireEvent.click(screen.getByRole("button", { name: t.postAll }));
    expect(confirm).toHaveBeenCalledWith(t.postConfirm);
    expect(deps.startJob).not.toHaveBeenCalledWith("b1", "post");

    confirm.mockReturnValueOnce(true);
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: t.postAll }));
    });
    expect(deps.startJob).toHaveBeenCalledWith("b1", "post");
    expect(await screen.findByText(`${t.postedTitle} 40`)).toBeInTheDocument();
  });

  it("sans droit de validation : brouillons seulement", async () => {
    setup({ canPost: false });
    await depositFile();
    await act(async () => {
      fireEvent.click(await screen.findByRole("button", { name: t.confirm }));
    });
    expect(await screen.findByRole("heading", { name: t.confirmedTitle })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: t.postAll })).toBeNull();
  });

  it("annulation du dépôt : plus de comptabilisation possible", async () => {
    const deps = setup();
    await depositFile();
    await act(async () => {
      fireEvent.click(await screen.findByRole("button", { name: t.cancel }));
    });
    expect(deps.cancel).toHaveBeenCalledWith("b1");
    expect(await screen.findByRole("heading", { name: t.cancelledTitle })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: t.confirm })).toBeNull();
  });
});
