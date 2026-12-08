// Lint rules for the browser client (static/js) and the 3D campus source.
import js from "@eslint/js";
import globals from "globals";

export default [
  js.configs.recommended,
  {
    files: ["static/js/**/*.js", "frontend/campus3d.js", "tests/js/**/*.js"],
    languageOptions: {
      ecmaVersion: 2023,
      sourceType: "module",
      globals: { ...globals.browser, google: "readonly" },
    },
    rules: {
      "no-unused-vars": ["error", { args: "after-used", argsIgnorePattern: "^_" }],
      "no-shadow": "error",
      "prefer-const": "error",
      eqeqeq: ["error", "always"],
      "no-var": "error",
      "no-implicit-globals": "error",
      "no-restricted-properties": ["error",
        { property: "innerHTML", message: "Build nodes with h() so user data is never parsed as HTML." },
        { property: "outerHTML", message: "Build nodes with h() so user data is never parsed as HTML." }],
    },
  },
];
