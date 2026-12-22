<template>
	<div class="border md:border-0 rounded-lg overflow-hidden mb-4">
		<button
			type="button"
			@click="mobileExpanded = !mobileExpanded"
			class="flex md:hidden w-full items-center justify-between gap-2 p-4 text-start bg-surface-gray-1"
			:class="{ 'border-b': mobileExpanded }"
		>
			<div class="flex items-center gap-2 min-w-0">
				<span class="lucide-file-text size-4 shrink-0 text-ink-gray-6" />
				<span class="font-semibold text-ink-gray-9 truncate">
					{{ __('Assignment') }}
				</span>
			</div>
			<span
				class="lucide-chevron-down size-4 shrink-0 text-ink-gray-6 transition-transform"
				:class="{ 'rotate-180': mobileExpanded }"
			/>
		</button>
		<div :class="{ 'hidden md:block': !mobileExpanded }">
			<Assignment
				:assignmentID="assignmentID"
				:submissionName="submissionName"
				:showTitle="false"
			/>
		</div>
	</div>
</template>
<script setup>
import { inject, ref } from 'vue'
import Assignment from '@/components/Assignment.vue'
import { provideStudentView } from '@/composables/useStudentView'

const user = inject('$user')
const mobileExpanded = ref(false)

const props = defineProps({
	assignmentID: {
		type: String,
		required: true,
	},
	submissionName: {
		type: String,
		default: 'new',
	},
	studentView: {
		type: Boolean,
		default: false,
	},
})

provideStudentView(user, () => props.studentView)
</script>
