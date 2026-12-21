import type { ComponentProps, ReactNode } from "react";

import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { describedBy } from "@/lib/a11y";

type Props = ComponentProps<typeof Input> & {
  label: string;
  name: string;
  hint?: ReactNode;
  /** Message d'erreur lié au champ (aria-invalid + aria-describedby). */
  error?: string;
};

/** Champ libellé, accessible (label associé, aide / erreur reliées par aria-describedby). */
export function Field({ label, name, hint, error, id, ...input }: Props) {
  const inputId = id ?? `champ-${name}`;
  const hintId = hint ? `${inputId}-aide` : undefined;
  const errorId = error ? `${inputId}-erreur` : undefined;
  return (
    <div className="flex flex-col gap-1.5">
      <Label htmlFor={inputId}>{label}</Label>
      <Input
        {...input}
        id={inputId}
        name={name}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy(hintId, errorId)}
        className={input.className ?? "min-h-11"}
      />
      {hint ? (
        <p id={hintId} className="text-muted-foreground text-xs">
          {hint}
        </p>
      ) : null}
      {error ? (
        <p id={errorId} role="alert" className="text-destructive text-xs">
          {error}
        </p>
      ) : null}
    </div>
  );
}

type SelectProps = ComponentProps<"select"> & {
  label: string;
  name: string;
  options: { value: string; label: string }[];
  hint?: ReactNode;
  error?: string;
};

/** Liste déroulante native : légère et utilisable sur tous les téléphones. */
export function SelectField({ label, name, options, id, className, hint, error, ...select }: SelectProps) {
  const selectId = id ?? `champ-${name}`;
  const hintId = hint ? `${selectId}-aide` : undefined;
  const errorId = error ? `${selectId}-erreur` : undefined;
  return (
    <div className="flex flex-col gap-1.5">
      <Label htmlFor={selectId}>{label}</Label>
      <select
        {...select}
        id={selectId}
        name={name}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy(hintId, errorId)}
        className={
          className ??
          "border-input bg-background min-h-11 w-full min-w-0 rounded-md border px-3 text-sm shadow-xs focus-visible:ring-[3px] focus-visible:ring-ring/50"
        }
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
      {hint ? (
        <p id={hintId} className="text-muted-foreground text-xs">
          {hint}
        </p>
      ) : null}
      {error ? (
        <p id={errorId} role="alert" className="text-destructive text-xs">
          {error}
        </p>
      ) : null}
    </div>
  );
}
