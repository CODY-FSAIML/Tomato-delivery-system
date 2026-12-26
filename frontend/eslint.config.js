import ts from "typescript-eslint";
export default [
  { ignores: ["dist/**", "node_modules/**"] },
  ...ts.configs.recommended,
];
