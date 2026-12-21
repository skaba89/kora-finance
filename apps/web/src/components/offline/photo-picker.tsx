"use client";

import { Camera } from "lucide-react";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { formatSize, shrinkImage } from "@/lib/attachments";
import type { Locale } from "@/lib/i18n/config";
import { interpolate } from "@/lib/i18n/interpolate";
import type { Dictionary } from "@/lib/i18n/server";
import { MAX_PHOTOS_PER_ITEM, PHOTO_TYPES, photoProblem } from "@/lib/offline/model";

/**
 * Photos de la pièce justificative, prises ou choisies sans réseau (2g3b). Les photos
 * sont réduites dans le navigateur (2000 px, JPEG) puis gardées en mémoire jusqu'à
 * l'enregistrement de la saisie, qui les range chiffrées sur l'appareil.
 */
export function PhotoPicker({
  photos,
  onChange,
  alreadyStored,
  labels,
  locale,
}: {
  photos: File[];
  onChange: (photos: File[]) => void;
  /** Photos déjà rangées pour cette saisie (correction d'une saisie refusée). */
  alreadyStored: number;
  labels: Dictionary["offline"];
  locale: Locale;
}) {
  const inputId = useId();
  const [problems, setProblems] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);

  const add = async (files: File[]) => {
    setBusy(true);
    const kept = [...photos];
    const refused: string[] = [];
    for (const original of files) {
      const file = await shrinkImage(original);
      const problem = photoProblem(file, alreadyStored + kept.length);
      if (problem === null) kept.push(file);
      else refused.push(interpolate(labels.photoProblems[problem], { name: original.name, max: MAX_PHOTOS_PER_ITEM }));
    }
    setProblems(refused);
    setBusy(false);
    onChange(kept);
  };

  return (
    <section aria-labelledby={`${inputId}-titre`} className="flex min-w-0 flex-col gap-2 rounded-xl border bg-card p-4">
      <h2 id={`${inputId}-titre`} className="font-medium">
        {labels.photosTitle}
      </h2>
      <p className="text-muted-foreground text-sm">{interpolate(labels.photosHint, { max: MAX_PHOTOS_PER_ITEM })}</p>
      <label
        htmlFor={inputId}
        className="border-input hover:bg-muted inline-flex min-h-11 w-fit cursor-pointer items-center gap-2 rounded-md border px-3 py-2 text-sm"
      >
        <Camera aria-hidden="true" className="size-4" />
        {busy ? labels.photosPreparing : labels.photosAdd}
      </label>
      <input
        id={inputId}
        type="file"
        multiple
        accept={PHOTO_TYPES.join(",")}
        className="sr-only"
        disabled={busy}
        onChange={(event) => {
          const files = Array.from(event.currentTarget.files ?? []);
          event.currentTarget.value = "";
          if (files.length > 0) void add(files);
        }}
      />
      {problems.length > 0 ? (
        <ul role="alert" className="text-destructive list-disc pl-5 text-sm">
          {problems.map((problem) => (
            <li key={problem}>{problem}</li>
          ))}
        </ul>
      ) : null}
      {photos.length > 0 ? (
        <ul className="flex flex-col gap-1 text-sm" aria-label={labels.photosSelected}>
          {photos.map((photo, index) => (
            <li key={`${photo.name}-${index}`} className="flex min-w-0 flex-wrap items-center gap-2">
              <span className="min-w-0 break-all">{photo.name}</span>
              <span className="text-muted-foreground">{formatSize(photo.size, locale)}</span>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                className="min-h-11"
                onClick={() => onChange(photos.filter((_, i) => i !== index))}
              >
                {labels.photoRemove}
              </Button>
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
