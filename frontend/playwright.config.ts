import { defineConfig } from "@playwright/test";
const sandbox=process.env.TEST_PACKAGED==="1"
const python=process.platform==="win32"?"..\\.venv\\Scripts\\python.exe":"python"
export default defineConfig({
  testDir: "tests",
  testMatch: sandbox?"demo.spec.ts":"*.spec.ts",
 webServer:sandbox?{command:python+" -B tests/serve_candidate.py "+(process.env.TEST_RELEASE===".qacandidate"?".qacandidate":"../release"),url:"http://127.0.0.1:4195/ready",reuseExistingServer:false}:undefined,
  timeout: 100000,
  workers: 1,
  use: {
    channel: "chrome",
    baseURL: sandbox?"http://127.0.0.1:4195":"http://127.0.0.1:4180",
    reducedMotion: "reduce",
    actionTimeout: 8000,
  },
});
