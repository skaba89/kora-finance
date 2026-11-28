import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { ActionForm } from "@/components/forms/action-form";
import { Field } from "@/components/forms/field";
import { InlineAction } from "@/components/forms/inline-action";
import { PageHeader } from "@/components/page-header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { addFirmMemberAction, revokeFirmMemberAction } from "@/lib/actions/firms";
import { getFirmMembers, getFirms } from "@/lib/dal";

export const metadata: Metadata = { title: "Collaborateurs du cabinet" };

export default async function FirmMembersPage({
  params,
}: PageProps<"/[lang]/cabinets/[firmId]/membres">) {
  const { firmId } = await params;
  const firm = (await getFirms()).find((item) => item.id === firmId);
  if (!firm || firm.role !== "CABINET_ADMIN") notFound();
  const members = await getFirmMembers(firmId);
  const collaborators = members.filter((item) => item.role === "CABINET_COLLABORATEUR");

  return (
    <main id="main-content" tabIndex={-1}>
      <nav aria-label="Navigation du cabinet" className="mb-4 text-sm">
        <Link href={`/cabinets/${firmId}`} className="text-primary underline">
          Retour au portefeuille
        </Link>
      </nav>
      <PageHeader
        title="Collaborateurs du cabinet"
        subtitle={`Gérez les membres de ${firm.name} et leurs accès.`}
      />
      <Card className="max-w-2xl">
        <CardHeader>
          <CardTitle className="text-base">Ajouter un collaborateur</CardTitle>
          <p className="text-muted-foreground text-sm">
            Cette personne doit déjà disposer d’un compte Kora Finance.
          </p>
        </CardHeader>
        <CardContent>
          <ActionForm
            action={addFirmMemberAction.bind(null, firmId)}
            submitLabel="Ajouter le collaborateur"
            pendingLabel="Ajout en cours…"
            resetOnSuccess
          >
            <Field label="Adresse email" name="email" type="email" maxLength={320} required />
          </ActionForm>
        </CardContent>
      </Card>
      <section className="mt-8" aria-labelledby="members-list-title">
        <h2 id="members-list-title" className="mb-3 text-base font-semibold">
          Membres du cabinet ({members.length})
        </h2>
        <ul className="grid gap-3 sm:grid-cols-2">
          {members.map((member) => (
            <li key={member.id}>
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">{member.full_name}</CardTitle>
                  <p className="text-muted-foreground break-all text-sm">{member.email}</p>
                  <p className="text-muted-foreground text-xs">
                    {member.role === "CABINET_ADMIN" ? "Administrateur" : "Collaborateur"}
                  </p>
                </CardHeader>
                {member.role === "CABINET_COLLABORATEUR" ? (
                  <CardContent>
                    <InlineAction
                      action={revokeFirmMemberAction.bind(null, firmId, member.id)}
                      label="Retirer du cabinet"
                      pendingLabel="Retrait en cours…"
                      variant="destructive"
                      confirm={`Retirer ${member.full_name} du cabinet ? Tous ses accès aux dossiers de ce cabinet seront également supprimés.`}
                      showSuccess
                    />
                  </CardContent>
                ) : null}
              </Card>
            </li>
          ))}
        </ul>
        {collaborators.length === 0 ? (
          <p className="text-muted-foreground mt-3 text-sm">
            Aucun collaborateur. Ajoutez un premier membre pour lui affecter des dossiers.
          </p>
        ) : null}
      </section>
    </main>
  );
}
