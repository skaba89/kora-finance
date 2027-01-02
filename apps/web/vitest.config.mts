import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  resolve: { tsconfigPaths: true },
  test: {
    environment: "jsdom",
    setupFiles: ["./vitest.setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
    // `server-only` lève une erreur hors d'un bundle serveur : neutralisé en test unitaire.
    alias: { "server-only": new URL("./src/test/empty-module.ts", import.meta.url).pathname },
    // F16 : couverture mesurée sur tout `src/` (fichiers non testés compris), hors tests,
    // code généré et outillage de test. Les composants serveur async, que Vitest ne sait
    // pas rendre, sont couverts par l'E2E : ce chiffre ne mesure que les tests unitaires.
    coverage: {
      provider: "v8",
      include: ["src/**/*.{ts,tsx}"],
      exclude: ["src/**/*.test.{ts,tsx}", "src/test/**", "src/lib/api/schema.ts", "src/**/*.d.ts"],
      reporter: ["text-summary", "json-summary"],
      reportsDirectory: "./coverage",
      // Seuil de NON-RÉGRESSION, fixé juste sous la mesure du 27 décembre 2026
      // (lignes 49,48 %, instructions 48,69 %, fonctions 43,07 %, branches 36,8 %).
      // Il interdit la baisse ; il ne qualifie pas la couverture de suffisante.
      // À relever à chaque gain mesuré, jamais à abaisser pour faire passer la CI.
      thresholds: { lines: 60, statements: 59, functions: 51, branches: 45 },
    },
  },
});
