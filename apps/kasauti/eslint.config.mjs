import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

const eslintConfig = defineConfig([
  ...nextVitals,
  ...nextTs,
  {
    files: ["app/**/*.tsx", "components/{landing,shared}/**/*.tsx", "components/theme-switcher.tsx", "dashboard/**/*.tsx", "dashboard-ui/**/*.tsx"],
    rules: {
      "no-restricted-imports": ["error", { paths: ["lucide-react","vadivam-react","@tabler/icons-react"].map(name=>({name,message:"Use the filled symbols in @/lib/icons."})) }],
    },
  },
  // Override default ignores of eslint-config-next.
  globalIgnores([
    // Default ignores of eslint-config-next:
    ".next/**",
    "out/**",
    "build/**",
    "next-env.d.ts",
  ]),
]);

export default eslintConfig;
