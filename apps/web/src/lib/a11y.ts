/** Assemble les identifiants pour aria-describedby (ignore les valeurs vides). */
export function describedBy(...ids: Array<string | undefined | null | false>): string | undefined {
  const joined = ids.filter((id): id is string => Boolean(id)).join(" ");
  return joined.length > 0 ? joined : undefined;
}
