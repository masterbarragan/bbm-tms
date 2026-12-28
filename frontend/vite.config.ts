import react from "@vitejs/plugin-react";
import { loadEnv } from "vite";
import { defineConfig } from "vitest/config";

export default defineConfig(({ command, mode }) => {
  // One .env at the repo root serves the backend and the frontend.
  const envDir = "..";
  const env = loadEnv(mode, envDir, "");
  if (command === "build" && !env.VITE_API_URL) {
    throw new Error("Set VITE_API_URL to the address of the API before building.");
  }
  return {
    plugins: [react()],
    envDir,
    server: { port: Number(env.FRONTEND_PORT || 5173), strictPort: true },
    test: {
      environment: "jsdom",
      setupFiles: "src/test/setup.ts",
      restoreMocks: true,
      env: { VITE_API_URL: "http://api.test" },
    },
  };
});
