import { copyFileSync, mkdirSync } from "node:fs"
import { dirname, resolve } from "node:path"
import { fileURLToPath } from "node:url"
import vue from "@vitejs/plugin-vue"
import { defineConfig } from "vite"

const here = dirname(fileURLToPath(import.meta.url))
const outDir = resolve(here, "../vouchstone_legalcrm/public/frontend")
const indexHtml = resolve(here, "../vouchstone_legalcrm/www/legalcrm.html")

// After a build, Frappe serves the SPA shell from www/legalcrm.html (Jinja fills the boot data).
const copyIndex = () => ({
	name: "vouchstone-legalcrm-copy-index",
	closeBundle() {
		mkdirSync(dirname(indexHtml), { recursive: true })
		copyFileSync(resolve(outDir, "index.html"), indexHtml)
	},
})

const site = process.env.VOUCHSTONE_LEGALCRM_SITE || "http://127.0.0.1:8000"

export default defineConfig({
	base: "/assets/vouchstone_legalcrm/frontend/",
	plugins: [vue(), copyIndex()],
	resolve: { alias: { "@": resolve(here, "src") } },
	build: { outDir, emptyOutDir: true, chunkSizeWarningLimit: 800 },
	server: {
		port: 8080,
		proxy: {
			"^/(api|app|assets|files|private|login)": { target: site, changeOrigin: true },
		},
	},
})
