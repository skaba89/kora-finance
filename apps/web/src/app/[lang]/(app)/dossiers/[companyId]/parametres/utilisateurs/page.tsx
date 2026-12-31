import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { DataTable } from "@/components/data-table";

import { ActionForm } from "@/components/forms/action-form";
import { Field, SelectField } from "@/components/forms/field";
import { InlineAction } from "@/components/forms/inline-action";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Badge } from "@/components/ui/badge";
import {
  addMemberAction,
  changeMemberRoleAction,
  removeMemberAction,
  resendInvitationAction,
  revokeInvitationAction,
} from "@/lib/actions/companies";
import { COMPANY_ROLES } from "@/lib/company-roles";
import { administers, can, getCompany, getCurrentUser, getInvitations, getMembers } from "@/lib/dal";
import { formatDate } from "@/lib/format";
import { interpolate } from "@/lib/i18n/interpolate";
import { getDictionary } from "@/lib/i18n/server";

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getDictionary();
  return { title: t.members.title };
}

export default async function MembersPage({
  params,
}: PageProps<"/[lang]/dossiers/[companyId]/parametres/utilisateurs">) {
  const { companyId } = await params;
  // Sans droit de lecture des membres (lecteur), « introuvable » plutôt qu'un 403 de l'API
  // affiché comme une erreur : même règle que les autres écrans réservés.
  const company = await getCompany(companyId);
  if (!can(company, "members:read")) notFound();
  const [{ t, locale }, members, invitations, me] = await Promise.all([
    getDictionary(),
    getMembers(companyId),
    getInvitations(companyId),
    getCurrentUser(),
  ]);
  const manage = can(company, "members:manage");
  // Retirer un accès reste possible sur un dossier archivé ; en donner un, non.
  const withdraw = manage || (administers(company) && company.permissions.includes("members:manage"));
  const roleOptions = COMPANY_ROLES.map((role) => ({ value: role, label: t.roles[role] }));

  return (
    <>
      <PageHeader title={t.members.title} subtitle={t.members.subtitle} actions={manage ? (
        // Le formulaire est sous les listes : raccourci visible dès l'arrivée sur la page.
        <Button asChild><a href="#donner-acces">{t.members.addTitle}</a></Button>
      ) : undefined} />
      <DataTable label={t.members.title}>
        <TableHeader>
          <TableRow>
            <TableHead>{t.members.name}</TableHead>
            <TableHead className="hidden sm:table-cell">{t.members.email}</TableHead>
            <TableHead>{t.members.role}</TableHead>
            {withdraw ? <TableHead>{t.common.actions}</TableHead> : null}
          </TableRow>
        </TableHeader>
        <TableBody>
          {members.map((member) => (
            <TableRow key={member.id}>
              <TableCell className="whitespace-normal">
                {member.full_name}
                {member.user_id === me.id ? <span className="text-muted-foreground"> ({t.members.you})</span> : null}
              </TableCell>
              <TableCell className="hidden sm:table-cell">{member.email}</TableCell>
              <TableCell>
                {manage ? (
                  <ActionForm
                    action={changeMemberRoleAction.bind(null, companyId, member.id)}
                    submitLabel={t.members.changeRole}
                    pendingLabel={t.common.pending}
                    variant="outline"
                    className="flex-row flex-wrap items-end gap-2"
                  >
                    <SelectField
                      label={t.members.role}
                      name="role"
                      id={`role-${member.id}`}
                      defaultValue={member.role}
                      options={roleOptions}
                    />
                  </ActionForm>
                ) : (
                  t.roles[member.role]
                )}
              </TableCell>
              {withdraw ? (
                <TableCell>
                  <InlineAction
                    action={removeMemberAction.bind(null, companyId, member.id)}
                    label={t.common.remove}
                    pendingLabel={t.common.pending}
                    variant="destructive"
                    confirm={interpolate(t.members.removeConfirm, { name: member.full_name })}
                  />
                </TableCell>
              ) : null}
            </TableRow>
          ))}
        </TableBody>
      </DataTable>

      <section className="mt-8" aria-labelledby="invitations-titre">
        <h2 id="invitations-titre" className="mb-2 text-base font-semibold">
          {t.members.invitationsTitle}
        </h2>
        {invitations.length === 0 ? (
          <p className="text-muted-foreground text-sm">{t.members.invitationsEmpty}</p>
        ) : (
          <DataTable label={`${t.members.invitationsTitle} — ${t.members.email}`}>
            <TableHeader>
              <TableRow>
                <TableHead>{t.members.email}</TableHead>
                <TableHead>{t.members.role}</TableHead>
                <TableHead className="hidden sm:table-cell">{t.members.expiresOn}</TableHead>
                {withdraw ? <TableHead>{t.common.actions}</TableHead> : null}
              </TableRow>
            </TableHeader>
            <TableBody>
              {invitations.map((invitation) => (
                <TableRow key={invitation.id}>
                  <TableCell className="whitespace-normal break-all">
                    {invitation.email}
                    {invitation.expired ? (
                      <Badge variant="destructive" className="ml-2">
                        {t.members.expired}
                      </Badge>
                    ) : invitation.sent_at === null ? (
                      <Badge variant="secondary" className="ml-2">
                        {t.members.notSent}
                      </Badge>
                    ) : null}
                  </TableCell>
                  <TableCell>{t.roles[invitation.role]}</TableCell>
                  <TableCell className="hidden sm:table-cell">
                    {formatDate(invitation.expires_at.slice(0, 10), locale)}
                  </TableCell>
                  {withdraw ? (
                    <TableCell>
                      <div className="flex flex-wrap gap-2">
                        {manage ? (
                          <InlineAction
                            action={resendInvitationAction.bind(null, companyId, invitation.id)}
                            label={t.members.resend}
                            pendingLabel={t.common.pending}
                            showSuccess
                          />
                        ) : null}
                        <InlineAction
                          action={revokeInvitationAction.bind(null, companyId, invitation.id)}
                          label={t.members.revoke}
                          pendingLabel={t.common.pending}
                          variant="destructive"
                          confirm={interpolate(t.members.revokeConfirm, { email: invitation.email })}
                        />
                      </div>
                    </TableCell>
                  ) : null}
                </TableRow>
              ))}
            </TableBody>
          </DataTable>
        )}
      </section>

      {manage ? (
        <Card id="donner-acces" className="mt-8 max-w-xl scroll-mt-4">
          <CardHeader>
            <CardTitle className="text-base">{t.members.addTitle}</CardTitle>
            <p className="text-muted-foreground text-sm">{t.members.addHint}</p>
          </CardHeader>
          <CardContent>
            <ActionForm
              action={addMemberAction.bind(null, companyId)}
              submitLabel={t.common.add}
              pendingLabel={t.common.pending}
              resetOnSuccess
            >
              <Field label={t.members.email} name="email" type="email" required />
              <SelectField label={t.members.role} name="role" defaultValue="PME_COMPTABLE" options={roleOptions} />
            </ActionForm>
            <details className="mt-4 text-sm" data-testid="guide-roles">
              <summary className="cursor-pointer font-medium">{t.members.roleGuideTitle}</summary>
              <dl className="mt-2 grid gap-2">
                {COMPANY_ROLES.map((role) => (
                  <div key={role}>
                    <dt className="font-medium">{t.roles[role]}</dt>
                    <dd className="text-muted-foreground">{t.members.roleGuide[role]}</dd>
                  </div>
                ))}
              </dl>
            </details>
          </CardContent>
        </Card>
      ) : null}
    </>
  );
}
