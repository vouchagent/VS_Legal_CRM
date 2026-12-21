<template>
	<aside class="hidden w-[15.5rem] shrink-0 flex-col border-r border-line bg-bg md:flex">
		<div class="flex h-12 items-center gap-2.5 px-3.5">
			<span class="grad flex h-6 w-6 items-center justify-center rounded-md text-xs font-bold text-white" aria-hidden="true">{{ (store.boot.firm_name || "V").slice(0, 1) }}</span>
			<div class="min-w-0 flex-1 truncate text-sm font-semibold tracking-tight">{{ store.boot.firm_name || "Vouchstone" }}</div>
			<button class="btn-ghost h-7 w-7 justify-center px-0" :aria-label="store.dark ? 'Use light theme' : 'Use dark theme'" :title="store.dark ? 'Light theme' : 'Dark theme'" @click="setDark(!store.dark)"><Icon :name="store.dark ? 'sun' : 'moon'" :size="15" /></button>
		</div>
		<div class="space-y-1.5 px-2.5 pb-1">
			<button class="flex h-8 w-full items-center gap-2 rounded-lg border border-line bg-surface px-2.5 text-left text-sm text-muted transition-colors hover:text-fg" @click="store.paletteOpen = true">
				<Icon name="search" :size="15" /><span class="flex-1 truncate">Search</span><kbd class="kbd">⌘K</kbd>
			</button>
			<button class="flex h-8 w-full items-center gap-2 rounded-lg px-2.5 text-left text-sm font-medium text-fg transition-colors hover:bg-ink/5" @click="store.newIntakeOpen = true">
				<Icon name="plus" :size="15" /><span class="flex-1">New intake</span><kbd class="kbd">N</kbd>
			</button>
		</div>
		<nav class="flex-1 overflow-y-auto px-2.5 pb-2" aria-label="Main">
			<template v-for="group in groups" :key="group.label">
				<div class="px-2.5 pb-1 pt-4 text-xs font-medium text-muted/80">{{ group.label }}</div>
				<RouterLink v-for="item in group.items" :key="item.to" :to="item.to" class="nav-item" active-class="nav-item-active">
					<Icon :name="item.icon" :size="15" />
					<span class="flex-1 truncate">{{ item.label }}</span>
					<span v-if="store.counts[item.count]" class="text-xs tabular-nums" :class="item.alert ? 'rounded-md bg-warn/15 px-1.5 font-semibold text-warn' : 'text-muted'">{{ store.counts[item.count] }}</span>
				</RouterLink>
			</template>
		</nav>
		<div class="flex items-center gap-2 border-t border-line px-3 py-2.5">
			<Avatar :name="store.boot.full_name || store.boot.firm_name" size="sm" />
			<div class="min-w-0 flex-1 truncate text-sm">{{ store.boot.full_name }}</div>
			<RouterLink v-if="store.boot.is_manager" to="/settings" class="btn-ghost h-7 w-7 justify-center px-0" aria-label="Settings" title="Settings"><Icon name="sliders" :size="15" /></RouterLink>
			<a href="/?cmd=web_logout" class="btn-ghost h-7 w-7 justify-center px-0" aria-label="Sign out" title="Sign out"><Icon name="logout" :size="15" /></a>
		</div>
	</aside>
</template>

<script setup>
import { setDark, store } from "../store"
import Avatar from "./Avatar.vue"
import Icon from "./Icon.vue"

const logo = "/assets/vouchstone_legalcrm/images/logo.svg"

const groups = [
	{ label: "Assistant", items: [{ to: "/agent", label: "Agent desk", icon: "sparkles", count: "agent", alert: true }] },
	{
		label: "Intake",
		items: [
			{ to: "/inbox", label: "Lead inbox", icon: "inbox", count: "inbox" },
			{ to: "/pipeline", label: "Pipeline", icon: "columns" },
			{ to: "/conversations", label: "Conversations", icon: "message" },
			{ to: "/workflows", label: "Workflows", icon: "send" },
			{ to: "/conflicts", label: "Conflict checks", icon: "shield", count: "conflicts", alert: true },
		],
	},
	{
		label: "Work",
		items: [
			{ to: "/matters", label: "Matters", icon: "briefcase", count: "matters" },
			{ to: "/documents", label: "Documents", icon: "file" },
			{ to: "/contacts", label: "Contacts", icon: "users" },
			{ to: "/tasks", label: "Tasks", icon: "check" },
			{ to: "/time", label: "Time", icon: "clock" },
		],
	},
	{
		label: "Firm",
		items: [
			{ to: "/reports", label: "Reports", icon: "chart" },
			{ to: "/connectors", label: "Connectors", icon: "plug" },
		],
	},
]
</script>
