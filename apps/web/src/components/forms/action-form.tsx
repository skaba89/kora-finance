"use client";

import { type ReactNode, useActionState, useEffect, useId, useRef } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { useFlash } from "@/components/flash/flash-context";
import type { ActionState } from "@/lib/actions/state";
import { cn } from "@/lib/utils";

const IDLE: ActionState = { status: "idle" };

type Props = {
  action: (state: ActionState, formData: FormData) => Promise<ActionState>;
  submitLabel: string;
  pendingLabel: string;
  children?: ReactNode;
  className?: string;
  /** Vide le formulaire après succès (ajout d'éléments en série). */
  resetOnSuccess?: boolean;
  variant?: "default" | "outline" | "destructive" | "secondary";
  /** Message de confirmation natif avant envoi (actions destructrices). */
  confirm?: string;
  /** Rendu des données renvoyées par l'action (ex. codes de secours). */
  renderResult?: (state: ActionState) => ReactNode;
};

/**
 * Formulaire branché sur une Server Action : fonctionne sans JavaScript (envoi
 * classique), affiche l'état d'envoi et les erreurs renvoyées par l'API.
 */
export function ActionForm({
  action,
  submitLabel,
  pendingLabel,
  children,
  className,
  resetOnSuccess,
  variant = "default",
  confirm,
  renderResult,
}: Props) {
  const [state, formAction, pending] = useActionState(action, IDLE);
  const formRef = useRef<HTMLFormElement>(null);
  const errorRef = useRef<HTMLDivElement>(null);
  const errorId = useId();

  // Hors du FlashProvider (pages publiques) : `hasFlash` est false et la
  // confirmation reste affichée en place, comme avant.
  const flashContext = useFlash();
  const hasFlash = flashContext !== null;
  const showFlash = flashContext?.showFlash;

  useEffect(() => {
    if (resetOnSuccess && state.status === "success") formRef.current?.reset();
  }, [state, resetOnSuccess]);

  // Succès porté par le bandeau sous le PageHeader — visible même sur une
  // page dense, là où la confirmation en place passait inaperçue (P2.3).
  useEffect(() => {
    if (hasFlash && state.status === "success" && state.message && showFlash) {
      showFlash(state.message);
    }
  }, [hasFlash, showFlash, state]);

  // WCAG 3.3.1 : après une erreur serveur, placer le focus sur l'alerte.
  useEffect(() => {
    if (state.status === "error" && state.message) {
      errorRef.current?.focus();
    }
  }, [state]);

  const showError = state.status === "error" && Boolean(state.message);

  return (
    <form
      ref={formRef}
      action={formAction}
      className={cn("flex flex-col gap-4", className)}
      aria-describedby={showError ? errorId : undefined}
      onSubmit={(event) => {
        if (confirm && !window.confirm(confirm)) event.preventDefault();
      }}
    >
      {children}
      {showError ? (
        <Alert
          ref={errorRef}
          id={errorId}
          variant="destructive"
          role="alert"
          tabIndex={-1}
          className="outline-none focus-visible:ring-3 focus-visible:ring-destructive/40"
        >
          <AlertDescription>
            <p>{state.message}</p>
            {state.errors && state.errors.length > 0 ? (
              <ul className="mt-1 list-disc pl-5">
                {state.errors.map((error) => (
                  <li key={error}>{error}</li>
                ))}
              </ul>
            ) : null}
          </AlertDescription>
        </Alert>
      ) : null}
      {!hasFlash && state.status === "success" && state.message ? (
        <p role="status" className="text-sm text-emerald-700 dark:text-emerald-400">
          {state.message}
        </p>
      ) : null}
      {renderResult ? renderResult(state) : null}
      <div>
        <Button type="submit" variant={variant} disabled={pending} aria-busy={pending}>
          {pending ? pendingLabel : submitLabel}
        </Button>
      </div>
    </form>
  );
}
