import js from "@eslint/js";
import hooks from "eslint-plugin-react-hooks";
import tseslint from "typescript-eslint";

const layer = (name, forbidden) => ({
  files: [`src/${name}/**`],
  rules: {
    "no-restricted-imports": [
      "error",
      { patterns: [{ group: forbidden, message: `A camada ${name} não pode depender desta.` }] },
    ],
  },
});

export default tseslint.config(
  { ignores: ["dist", "test-results", "playwright-report"] },
  js.configs.recommended,
  tseslint.configs.recommended,
  { plugins: { "react-hooks": hooks }, rules: hooks.configs.recommended.rules },
  // As dependências só apontam para dentro. Os motivos estão em docs/architecture.md.
  layer("domain", ["react", "**/infrastructure/**", "**/application/**", "**/presentation/**"]),
  layer("infrastructure", ["react", "**/application/**", "**/presentation/**"]),
  layer("application", ["**/presentation/**"]),
  layer("presentation", ["**/infrastructure/**"]),
);
