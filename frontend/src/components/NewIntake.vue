<template>
	<Modal :open="store.newIntakeOpen" title="New intake" @close="store.newIntakeOpen = false">
		<form id="new-intake" class="grid grid-cols-2 gap-3" @submit.prevent="save">
			<div><label class="label" for="ni-first">First name *</label><input id="ni-first" v-model="f.first_name" class="input" required /></div>
			<div><label class="label" for="ni-last">Last name</label><input id="ni-last" v-model="f.last_name" class="input" /></div>
			<div><label class="label" for="ni-email">Email</label><input id="ni-email" v-model="f.email" type="email" class="input" /></div>
			<div><label class="label" for="ni-phone">Phone</label><input id="ni-phone" v-model="f.mobile_no" class="input" /></div>
			<div class="col-span-2">
				<label class="label" for="ni-area">Practice area</label>
				<select id="ni-area" v-model="f.practice_area" class="input">
					<option value="">Not sure yet</option>
					<option v-for="p in store.lookups.practice_areas" :key="p">{{ p }}</option>
				</select>
			</div>
			<div class="col-span-2">
				<label class="label" for="ni-source">How did they reach you?</label>
				<select id="ni-source" v-model="f.source" class="input">
					<option value="">Not known</option>
					<option v-for="s in store.boot.lead_sources" :key="s">{{ s }}</option>
				</select>
			</div>
			<div class="col-span-2">
				<label class="label" for="ni-adverse">Other parties involved (one per line)</label>
				<textarea id="ni-adverse" v-model="f.adverse_parties" class="input" rows="3"></textarea>
				<p class="mt-1 text-xs text-muted">A conflict check runs automatically when you save.</p>
			</div>
		</form>
		<template #footer>
			<button class="btn" @click="store.newIntakeOpen = false">Cancel</button>
			<button class="btn-primary" form="new-intake" type="submit" :disabled="saving">Create lead</button>
		</template>
	</Modal>
</template>

<script setup>
import { reactive, ref } from "vue"
import { useRouter } from "vue-router"
import { W, call } from "../api"
import { run, store } from "../store"
import Modal from "./Modal.vue"

const router = useRouter()
const blank = () => ({ first_name: "", last_name: "", email: "", mobile_no: "", practice_area: "", adverse_parties: "", source: "" })
const f = reactive(blank())
const saving = ref(false)
async function save() {
	saving.value = true
	try {
		const name = await run(() => call(W("quick_lead"), { ...f, practice_area: f.practice_area || null, source: f.source || null }), "Lead created")
		Object.assign(f, blank())
		store.newIntakeOpen = false
		router.push(`/lead/${name}`)
	} finally {
		saving.value = false
	}
}
</script>
