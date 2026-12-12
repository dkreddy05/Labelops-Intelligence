import js from "@eslint/js";
import importPlugin from "eslint-plugin-import";
import reactHooks from "eslint-plugin-react-hooks";
import reactRefresh from "eslint-plugin-react-refresh";
import globals from "globals";
import tseslint from "typescript-eslint";

const MODULE_NAMES = [
  "impact-engine",
  "authoring",
  "compliance",
  "translation",
  "artwork-verification",
  "workflow",
];

const BROWSER_STORAGE_RESTRICTION = [
  {
    name: "localStorage",
    message:
      "Do not persist medical-device, regulatory, or actor data in localStorage (Scope 5.1 security requirement).",
  },
  {
    name: "sessionStorage",
    message:
      "Do not persist medical-device, regulatory, or actor data in sessionStorage (Scope 5.1 security requirement).",
  },
  {
    name: "indexedDB",
    message:
      "Do not persist medical-device or regulatory data in indexedDB (Scope 5.1 security requirement).",
  },
];

export default tseslint.config(
  { ignores: ["dist", "node_modules", "coverage"] },
  {
    extends: [js.configs.recommended, ...tseslint.configs.strictTypeChecked],
    files: ["**/*.{ts,tsx}"],
    languageOptions: {
      ecmaVersion: 2022,
      globals: globals.browser,
      parserOptions: {
        project: ["./tsconfig.app.json", "./tsconfig.node.json"],
        tsconfigRootDir: import.meta.dirname,
      },
    },
    plugins: {
      import: importPlugin,
      "react-hooks": reactHooks,
      "react-refresh": reactRefresh,
    },
    rules: {
      ...reactHooks.configs.recommended.rules,
      "react-refresh/only-export-components": ["warn", { allowConstantExport: true }],
      "import/no-duplicates": "error",
      "no-restricted-globals": ["error", ...BROWSER_STORAGE_RESTRICTION],
      "no-restricted-properties": [
        "error",
        {
          object: "window",
          property: "localStorage",
          message: BROWSER_STORAGE_RESTRICTION[0].message,
        },
        {
          object: "window",
          property: "sessionStorage",
          message: BROWSER_STORAGE_RESTRICTION[1].message,
        },
        {
          object: "window",
          property: "indexedDB",
          message: BROWSER_STORAGE_RESTRICTION[2].message,
        },
        {
          object: "globalThis",
          property: "localStorage",
          message: BROWSER_STORAGE_RESTRICTION[0].message,
        },
        {
          object: "globalThis",
          property: "sessionStorage",
          message: BROWSER_STORAGE_RESTRICTION[1].message,
        },
        {
          object: "globalThis",
          property: "indexedDB",
          message: BROWSER_STORAGE_RESTRICTION[2].message,
        },
      ],
    },
  },
  {
    files: ["src/shared/**/*.{ts,tsx}"],
    rules: {
      "no-restricted-imports": [
        "error",
        {
          patterns: [
            {
              group: [
                "@/app/*",
                "@/app/**",
                "@/modules/*",
                "@/modules/**",
                "../app/*",
                "../modules/*",
                "../../app/*",
                "../../modules/*",
              ],
              message: "src/shared/ must not depend on src/app/ or src/modules/.",
            },
          ],
        },
      ],
    },
  },
  ...MODULE_NAMES.map((mod) => {
    const siblingPatterns = MODULE_NAMES.filter((other) => other !== mod).flatMap((other) => [
      `@/modules/${other}`,
      `@/modules/${other}/*`,
      `@/modules/${other}/**`,
      `../${other}`,
      `../${other}/*`,
      `../../${other}`,
      `../../${other}/*`,
    ]);
    return {
      files: [`src/modules/${mod}/**/*.{ts,tsx}`],
      rules: {
        "no-restricted-imports": [
          "error",
          {
            patterns: [
              {
                group: ["@/app/*", "@/app/**", "../../app/*", "../../../app/*"],
                message: `Module '${mod}' must not import from src/app/.`,
              },
              {
                group: siblingPatterns,
                message: `Module '${mod}' must not import sibling modules; move shared abstractions into src/shared/.`,
              },
            ],
          },
        ],
      },
    };
  }),
  {
    files: ["src/app/**/*.{ts,tsx}"],
    rules: {
      "no-restricted-imports": [
        "error",
        {
          patterns: [
            {
              group: ["@/modules/*/*", "@/modules/*/**", "../modules/*/*", "../../modules/*/*"],
              message: "src/app/ must import modules only via their public barrel (@/modules/<name>).",
            },
          ],
        },
      ],
    },
  },
  {
    files: ["**/*.test.{ts,tsx}", "src/test/**/*.{ts,tsx}", "src/app/providers/*.tsx"],
    rules: {
      "react-refresh/only-export-components": "off",
    },
  },
);
