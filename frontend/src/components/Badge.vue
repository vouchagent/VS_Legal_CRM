<template>
	<span class="inline-flex items-center gap-1 whitespace-nowrap rounded-md px-1.5 py-0.5 text-xs font-medium" :class="tone">
		<span class="h-1.5 w-1.5 rounded-full bg-current" aria-hidden="true"></span>{{ label }}
	</span>
</template>

<script setup>
import { computed } from "vue"

const props = defineProps({ label: String, kind: String })
const GOOD = ["Clear", "Signed", "Engaged", "Won", "Open", "Connected", "Completed", "Processed", "Success", "Paid", "Done", "Waived"]
const WARN = ["Possible Conflict", "Pending", "Sent", "Viewed", "Engagement sent", "Conflict check", "Partial", "Queued", "Unpaid", "Scheduled", "Medium", "Not reviewed"]
const BAD = ["Conflict", "High", "Declined", "Lost", "Error", "Failed", "Dead", "Voided", "No-show"]
const tone = computed(() => {
	const k = props.kind || props.label
	if (BAD.includes(k)) return "bg-bad/10 text-bad"
	if (WARN.includes(k)) return "bg-warn/10 text-warn"
	if (GOOD.includes(k)) return "bg-good/10 text-good"
	return "bg-bg text-muted"
})
</script>
