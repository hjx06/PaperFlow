import { defineConfig, loadEnv } from "vite";
import vue from "@vitejs/plugin-vue";
import tailwind from "@tailwindcss/vite";
import { fileURLToPath, URL } from "node:url";
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd());
  return {
    optimizeDeps: {
      include: ["element-plus", "element-plus/es/components/button/style/css", "axios","element-plus/es/components/dialog/style/css","element-plus/es/components/message/style/css"],
    },
    plugins: [vue(), tailwind()],
    resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
    server: {
      host: "localhost",
      port: Number(env.VITE_PORT || 5173),
      strictPort: true,
      proxy: {
        "/api": { target: env.VITE_PROXY_TARGET || "http://127.0.0.1:8000", changeOrigin: true },
      },
    },
  };
});
