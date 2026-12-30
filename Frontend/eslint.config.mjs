import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";

const eslintConfig = defineConfig([
  ...nextVitals,
  {
    files: ["**/*.{js,jsx,mjs,ts,tsx,mts,cts}"],
    rules: {
      // Apostrophes and quotes in JSX text render fine.
      "react/no-unescaped-entities": "off",
      // React Compiler guidance; the app does not use the compiler, so these
      // are advice to work through rather than build failures.
      "react-hooks/set-state-in-effect": "warn",
      "react-hooks/immutability": "warn",
    },
  },
  {
    // Inline jest.mock() factories return anonymous components.
    files: ["**/*.test.js", "**/__mocks__/**"],
    rules: { "react/display-name": "off" },
  },
  globalIgnores([
    "node_modules/**",
    ".next/**",
    "out/**",
    "build/**",
    "coverage/**",
    "next-env.d.ts",
  ]),
]);

export default eslintConfig;
