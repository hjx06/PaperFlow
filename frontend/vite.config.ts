import { defineConfig, loadEnv } from "vite";
import { copyFileSync, readdirSync, mkdirSync } from "node:fs";
import vue from "@vitejs/plugin-vue";
import tailwind from "@tailwindcss/vite";
import { fileURLToPath, URL } from "node:url";
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd());
  // 与应用使用同一份锁定版本。构建后由 Vite 将本地字库复制到 dist。
  for (const folder of ["cmaps", "standard_fonts", "wasm", "iccs"]) {
    const src = "node_modules/pdfjs-dist/" + folder,
      dest = "public/pdfjs/" + folder;
    mkdirSync(dest, { recursive: true });
    for (const file of readdirSync(src)) copyFileSync(src + "/" + file, dest + "/" + file);
  }
  return {
    optimizeDeps: {
      include: [
        "element-plus",
        "element-plus/es/components/button/style/css",
        "axios",
        "element-plus/es/components/dialog/style/css",
        "element-plus/es/components/message/style/css",
      ],
    },
    plugins: [vue(), tailwind()],
    resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
    server: {
      host: "localhost",
      port: Number(env.VITE_PORT || 5173),
      strictPort: true,
      proxy: {
        "/api": {
          target: env.VITE_PROXY_TARGET || "http://127.0.0.1:8000",
          changeOrigin: true,
          configure(proxy) {
            // 浏览器停止读取时，代理也须断开上游，避免继续生成。
            proxy.on("proxyReq", (upstream, req, res) => {
              if (req.url?.endsWith("/ai/stream"))
                res.once("close", () => {
                  if (!res.writableEnded) upstream.destroy();
                });
            });
          },
        },
      },
    },
  };
});
