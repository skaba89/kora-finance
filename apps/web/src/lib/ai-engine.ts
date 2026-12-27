/**
 * Moteur IA annoncé avant un envoi ou sur une réponse : Claude (Anthropic,
 * sous-traitant) ou modèle local de la passerelle DSIG. Le texte de l'écran ne doit
 * jamais nommer un autre destinataire que celui qui reçoit réellement les données.
 */
export type AiEngine = "claude" | "dsig" | "disabled";

/** Moteur d'une réponse déjà produite, d'après le modèle enregistré avec elle. */
export function engineOfModel(model: string | null | undefined): AiEngine | null {
  if (!model) return null;
  return model.startsWith("claude") ? "claude" : "dsig";
}
