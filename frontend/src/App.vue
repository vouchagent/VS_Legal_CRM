<template>
	<div class="flex h-full">
		<Sidebar />
		<div class="flex min-w-0 flex-1 flex-col">
			<TopBar />
			<div class="flex min-h-0 flex-1">
				<main class="min-w-0 flex-1 overflow-y-auto" style="background: radial-gradient(60rem 22rem at 85% -8rem, rgb(124 92 240 / 0.07), transparent), radial-gradient(50rem 20rem at 5% -10rem, rgb(214 85 184 / 0.05), transparent)">
					<RouterView :key="$route.fullPath" />
				</main>
				<DayRail v-if="store.railOpen" />
			</div>
		</div>
		<CommandPalette />
		<NewIntake />
		<Toasts />
	</div>
</template>

<script setup>
import { onBeforeUnmount, onMounted } from "vue"
import { useRouter } from "vue-router"
import DayRail from "./components/DayRail.vue"
import CommandPalette from "./components/CommandPalette.vue"
import NewIntake from "./components/NewIntake.vue"
import Sidebar from "./components/Sidebar.vue"
import Toasts from "./components/Toasts.vue"
import TopBar from "./components/TopBar.vue"
import { loadCounts, store } from "./store"
import { loadTimers } from "./timers"

const router = useRouter()
router.afterEach(() => loadCounts())
let pending = ""
function onKey(e) {
	const typing = ["INPUT", "TEXTAREA", "SELECT"].includes(e.target.tagName) || e.target.isContentEditable
	if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
		e.preventDefault()
		store.paletteOpen = !store.paletteOpen
		return
	}
	if (typing || e.metaKey || e.ctrlKey || e.altKey) return
	// "g" then a letter jumps between sections, like many modern CRMs.
	if (pending === "g") {
		const map = { i: "/inbox", p: "/pipeline", m: "/matters", t: "/tasks", c: "/conflicts", r: "/reports", k: "/connectors" }
		if (map[e.key]) router.push(map[e.key])
		pending = ""
		return
	}
	if (e.key === "g") pending = "g"
	else if (e.key === "n") store.newIntakeOpen = true
	else if (e.key === "/") {
		e.preventDefault()
		store.paletteOpen = true
	}
}
onMounted(() => {
	window.addEventListener("keydown", onKey)
	loadTimers()
})
onBeforeUnmount(() => window.removeEventListener("keydown", onKey))
</script>
