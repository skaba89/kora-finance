import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { ActionForm } from "@/components/forms/action-form";
import { SelectField } from "@/components/forms/field";
import { InlineAction } from "@/components/forms/inline-action";
import { PageHeader } from "@/components/page-header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { assignFirmCollaboratorAction, revokeFirmAssignmentAction } from "@/lib/actions/firms";
import { getFirmAssignments, getFirmMembers, getFirmPortfolio, getFirms } from "@/lib/dal";

export const metadata: Metadata = { title: "Affectations des collaborateurs" };

export default async function FirmAssignmentsPage({
  params,
}: PageProps<"/[lang]/cabinets/[firmId]/affectations">) {
  const { firmId } = await params;
  const firms = await getFirms();
  const firm = firms.find((item) => item.id === firmId);
  // Masquage UX uniquement : le backend impose également CABINET_ADMIN.
  if (!firm || firm.role !== "CABINET_ADMIN") notFound();

  const [members, companies, assignments] = await Promise.all([
    getFirmMembers(firmId),
    getFirmPortfolio(firmId),
    getFirmAssignments(firmId),
  ]);
  const collaborators = members.filter((member) => member.role === "CABINET_COLLABORATEUR");

  return (
    <main id="main-content" tabIndex={-1}>
      <nav aria-label="Navigation des cabinets" className="mb-4 text-sm">
        <Link href={`/cabinets/${firmId}`} className="text-primary underline">
          Retour au portefeuille
        </Link>
      </nav>
      <PageHeader
        title="Affecter les collaborateurs"
        subtitle={`Cabinet ${firm.name} — attribuez uniquement les dossiers de ce cabinet.`}
      />
      <Card className="max-w-2xl">
        <CardHeader>
          <CardTitle className="text-base">Nouvelle affectation</CardTitle>
          <p className="text-muted-foreground text-sm">
            Le collaborateur pourra consulter et gérer le dossier selon ses permissions.
            Les affectations existantes sont refusées par l’API.
          </p>
        </CardHeader>
        <CardContent>
          {collaborators.length === 0 || companies.length === 0 ? (
            <p className="text-muted-foreground text-sm">
              {collaborators.length === 0
                ? "Ajoutez d’abord un collaborateur au cabinet pour pouvoir l’affecter."
                : "Aucun dossier client disponible dans le cabinet."}
            </p>
          ) : (
            <ActionForm
              action={assignFirmCollaboratorAction.bind(null, firmId)}
              submitLabel="Affecter au dossier"
              pendingLabel="Affectation en cours…"
            >
              <SelectField
                label="Collaborateur"
                name="firm_membership_id"
                required
                defaultValue=""
                options={[
                  { value: "", label: "Choisir un collaborateur" },
                  ...collaborators.map((member) => ({
                    value: member.id,
                    label: `${member.full_name} — ${member.email}`,
                  })),
                ]}
              />
              <SelectField
                label="Dossier client"
                name="company_id"
                required
                defaultValue=""
                options={[
                  { value: "", label: "Choisir un dossier client" },
                  ...companies.map((company) => ({
                    value: company.id,
                    label: company.legal_name,
                  })),
                ]}
              />
            </ActionForm>
          )}
        </CardContent>
      </Card>
      <section className="mt-8" aria-labelledby="active-assignments-title">
        <h2 id="active-assignments-title" className="mb-3 text-base font-semibold">
          Affectations actives ({assignments.length})
        </h2>
        {assignments.length === 0 ? (
          <p className="text-muted-foreground text-sm">
            Aucun dossier n’est actuellement affecté à un collaborateur.
          </p>
        ) : (
          <ul className="grid gap-3 sm:grid-cols-2">
            {assignments.map((assignment) => (
              <li key={assignment.id}>
                <Card>
                  <CardHeader>
                    <CardTitle className="text-base">{assignment.company_legal_name}</CardTitle>
                    <p className="text-muted-foreground break-words text-sm">
                      {assignment.full_name} — {assignment.email}
                    </p>
                  </CardHeader>
                  <CardContent>
                    <InlineAction
                      action={revokeFirmAssignmentAction.bind(null, firmId, assignment.id)}
                      label="Retirer cet accès"
                      pendingLabel="Retrait en cours…"
                      variant="destructive"
                      confirm={`Retirer l'accès de ${assignment.full_name} au dossier ${assignment.company_legal_name} ? Le collaborateur restera membre du cabinet.`}
                      showSuccess
                    />
                  </CardContent>
                </Card>
              </li>
            ))}
          </ul>
        )}
      </section>
    </main>
  );
}
