// Client-side paging for lists that arrive whole. `source` is a ref/computed array.
import { computed, ref, watch } from "vue"

export function usePager(source, size = 10) {
	const page = ref(1)
	const per = ref(size)
	const total = computed(() => source.value?.length || 0)
	const pages = computed(() => Math.max(1, Math.ceil(total.value / per.value)))
	watch([total, per], () => {
		if (page.value > pages.value) page.value = pages.value
	})
	const items = computed(() => (source.value || []).slice((page.value - 1) * per.value, page.value * per.value))
	return { page, per, total, pages, items }
}
