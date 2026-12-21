import { createRouter, createWebHistory } from "vue-router"

const routes = [
	{ path: "/", redirect: "/inbox" },
	{ path: "/agent", name: "Agent", component: () => import("./pages/Agent.vue") },
	{ path: "/inbox", name: "Inbox", component: () => import("./pages/Inbox.vue") },
	{ path: "/pipeline", name: "Pipeline", component: () => import("./pages/Pipeline.vue") },
	{ path: "/lead/:name", name: "Lead", component: () => import("./pages/LeadRecord.vue"), props: true },
	{ path: "/deal/:name", name: "Deal", component: () => import("./pages/DealRecord.vue"), props: true },
	{ path: "/conflicts", name: "Conflicts", component: () => import("./pages/Conflicts.vue") },
	{ path: "/conflicts/:name", name: "ConflictReview", component: () => import("./pages/ConflictReview.vue"), props: true },
	{ path: "/matters", name: "Matters", component: () => import("./pages/Matters.vue") },
	{ path: "/matter/:name", name: "Matter", component: () => import("./pages/Matter360.vue"), props: true },
	{ path: "/documents", name: "Documents", component: () => import("./pages/Documents.vue") },
	{ path: "/documents/:name", name: "Document", component: () => import("./pages/DocumentEditor.vue"), props: true },
	{ path: "/contacts", name: "Contacts", component: () => import("./pages/Contacts.vue") },
	{ path: "/tasks", name: "Tasks", component: () => import("./pages/Tasks.vue") },
	{ path: "/time", name: "Time", component: () => import("./pages/Time.vue") },
	{ path: "/conversations", name: "Conversations", component: () => import("./pages/Conversations.vue") },
	{ path: "/workflows", name: "Workflows", component: () => import("./pages/Workflows.vue") },
	{ path: "/reports", name: "Reports", component: () => import("./pages/Reports.vue") },
	{ path: "/connectors", name: "Connectors", component: () => import("./pages/Connectors.vue") },
	{ path: "/connectors/:name", name: "ConnectorAccount", component: () => import("./pages/ConnectorAccount.vue"), props: true },
	{ path: "/settings", name: "Settings", component: () => import("./pages/Settings.vue") },
	{ path: "/:pathMatch(.*)*", redirect: "/inbox" },
]

export const router = createRouter({ history: createWebHistory("/legalcrm/"), routes })
