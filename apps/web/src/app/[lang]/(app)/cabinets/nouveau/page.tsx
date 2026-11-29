import type { Metadata } from "next";
import { connection } from "next/server";
import { Suspense } from "react";

import { ActionForm } from "@/components/forms/action-form";
import { Field } from "@/components/forms/field";
import { PageHeader, PageSkeleton } from "@/components/page-header";
import { createFirmAction } from "@/lib/actions/firms";
import { getDictionary } from "@/lib/i18n/server";

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getDictionary();
  return { title: t.cabinets.createTitle };
}

async function CreateFirmForm() {
  await connection();
  const { t } = await getDictionary();
  return (
    <ActionForm
      action={createFirmAction}
      submitLabel={t.common.create}
      pendingLabel={t.common.pending}
      className="max-w-xl"
    >
      <Field label={t.cabinets.name} name="name" required maxLength={200} />
    </ActionForm>
  );
}

export default async function NewFirmPage() {
  const { t } = await getDictionary();
  return (
    <main id="main-content" tabIndex={-1}>
      <PageHeader title={t.cabinets.createTitle} subtitle={t.cabinets.createSubtitle} />
      <Suspense fallback={<PageSkeleton />}>
        <CreateFirmForm />
      </Suspense>
    </main>
  );
}
