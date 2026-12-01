"use client";

import { Eye, EyeOff } from "lucide-react";
import { type ComponentProps, useEffect, useRef, useState } from "react";

import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { cn } from "@/lib/utils";

type Props = Omit<ComponentProps<typeof Input>, "type"> & {
  label: string;
  name: string;
  showLabel: string;
  hideLabel: string;
};

/** Mot de passe affichable à la demande ; toujours masqué de nouveau à l'envoi. */
export function PasswordField({ label, name, id, showLabel, hideLabel, className, ...input }: Props) {
  const inputId = id ?? `champ-${name}`;
  const [visible, setVisible] = useState(false);
  const root = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const form = root.current?.closest("form");
    const hide = () => setVisible(false);
    form?.addEventListener("submit", hide);
    return () => form?.removeEventListener("submit", hide);
  }, []);

  const Icon = visible ? EyeOff : Eye;
  return (
    <div ref={root} className="flex flex-col gap-1.5">
      <Label htmlFor={inputId}>{label}</Label>
      <div className="relative">
        <Input
          {...input}
          id={inputId}
          name={name}
          type={visible ? "text" : "password"}
          className={cn("min-h-11 pr-12", className)}
        />
        {/* Nom porté par le texte, pas par aria-label : le champ reste le seul élément libellé « Mot de passe ». */}
        <button
          type="button"
          aria-controls={inputId}
          onClick={() => setVisible((value) => !value)}
          className="text-muted-foreground hover:text-foreground absolute inset-y-0 right-0 flex w-11 cursor-pointer items-center justify-center rounded-xl transition-colors focus-visible:-outline-offset-4"
        >
          <Icon aria-hidden className="size-5" />
          <span className="sr-only">{visible ? hideLabel : showLabel}</span>
        </button>
      </div>
    </div>
  );
}
