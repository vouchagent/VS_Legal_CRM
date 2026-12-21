<template>
	<Teleport to="body">
		<div v-if="store.paletteOpen" class="fixed inset-0 z-50 flex items-start justify-center bg-black/40 p-4 pt-[12vh]" @mousedown.self="close">
			<div role="dialog" aria-modal="true" aria-label="Search" class="w-full max-w-xl overflow-hidden rounded-lg border border-line bg-surface shadow-xl">
				<input
					ref="input"
					v-model="q"
					class="w-full border-b border-line bg-transparent px-4 py-3 text-base outline-none"
					placeholder="Search leads, deals, matters, contacts — or type a command"
					aria-label="Search"
					@keydown.down.prevent="move(1)"
					@keydown.up.prevent="move(-1)"
					@keydown.enter.prevent="choose(items[active])"
					@keydown.esc="close"
				/>
				<ul class="max-h-80 overflow-y-auto py-1" role="listbox">
					<li
						v-for="(item, i) in items"
						:key="item.type + item.route"
						role="option"
						:aria-selected="i === active"
						class="flex cursor-pointer items-center justify-between px-4 py-2 text-sm"
						:class="i === active ? 'bg-accent/15' : ''"
						@mouseenter="active = i"
						@click="choose(item)"
					>
						<span class="truncate"><span class="font-medium">{{ item.title }}</span> <span class="text-muted">{{ item.subtitle }}</span></span>
						<span class="text-xs text-muted">{{ item.type }}</span>
					</li>
					<li v-if="!items.length" class="px-4 py-6 text-center text-sm text-muted">{{ q.length < 2 ? "Type at least two letters" : "No matches" }}</li>
				</ul>
			</div>
		</div>
	</Teleport>
</template>

<script setup>
import { computed, nextTick, ref, watch } from "vue"
import { useRouter } from "vue-router"
import { W, call } from "../api"
import { store } from "../store"

const router = useRouter()
const q = ref("")
const results = ref([])
const active = ref(0)
const input = ref(null)
const commands = [
	{ type: "Go to", title: "Lead inbox", route: "/inbox" },
	{ type: "Go to", title: "Intake pipeline", route: "/pipeline" },
	{ type: "Go to", title: "Matters", route: "/matters" },
	{ type: "Go to", title: "Conflict checks", route: "/conflicts" },
	{ type: "Go to", title: "Reports", route: "/reports" },
	{ type: "Go to", title: "Connectors", route: "/connectors" },
	{ type: "Action", title: "New intake", route: "#new" },
]
const items = computed(() => {
	const term = q.value.toLowerCase()
	const cmds = commands.filter((c) => !term || c.title.toLowerCase().includes(term))
	return [...results.value, ...cmds]
})
let timer
watch(q, (value) => {
	active.value = 0
	clearTimeout(timer)
	if (value.trim().length < 2) {
		results.value = []
		return
	}
	timer = setTimeout(async () => {
		results.value = (await call(W("search"), { q: value }, { get: true }).catch(() => [])) || []
	}, 150)
})
watch(
	() => store.paletteOpen,
	(open) => {
		if (open) {
			q.value = ""
			nextTick(() => input.value?.focus())
		}
	},
)
function move(d) {
	active.value = (active.value + d + items.value.length) % Math.max(items.value.length, 1)
}
function close() {
	store.paletteOpen = false
}
function choose(item) {
	if (!item) return
	close()
	if (item.route === "#new") store.newIntakeOpen = true
	else router.push(item.route)
}
</script>
