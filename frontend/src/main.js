import "@fontsource-variable/inter"
import "@fontsource-variable/jetbrains-mono"
import "./style.css"
import { createApp } from "vue"
import App from "./App.vue"
import { router } from "./router"
import { loadBoot, setDark, store, toast } from "./store"

setDark(store.dark)
loadBoot().catch(() => {})
// A failed load must never leave a silent blank page: say what went wrong.
function report(e) {
	// Browser extensions reject promises on our page too; only report our own failures.
	if (!(e instanceof Error) || !/vouchstone_legalcrm/.test(e.stack || "")) return
	console.error(e)
	toast(e?.message || "Something went wrong loading this page", "error")
}
window.addEventListener("unhandledrejection", (e) => report(e.reason))
const app = createApp(App)
app.config.errorHandler = report
app.use(router).mount("#app")
