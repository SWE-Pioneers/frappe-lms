<template>
	<div class="mb-4" :class="{ 'border rounded-lg overflow-hidden': isMobile }">
		<button
			v-if="isMobile"
			type="button"
			@click="isOpen = !isOpen"
			class="flex w-full items-center justify-between gap-2 p-4 text-start bg-surface-gray-1"
			:class="{ 'border-b': isOpen }"
		>
			<div class="flex items-center gap-2 min-w-0">
				<span class="lucide-file-text size-4 shrink-0 text-ink-gray-6" />
				<span class="font-semibold text-ink-gray-9 truncate">
					{{ __('Assignment') }}
				</span>
			</div>
			<span
				class="lucide-chevron-down size-4 shrink-0 text-ink-gray-6 transition-transform duration-200"
				:class="{ 'rotate-180': isOpen }"
			/>
		</button>
		<div v-show="!isMobile || isOpen">
			<Assignment
				:assignmentID="assignmentID"
				:submissionName="submissionName"
				:showTitle="false"
			/>
		</div>
	</div>
</template>
<script setup>
import { inject, ref, watch } from 'vue'
import Assignment from '@/components/Assignment.vue'
import { provideStudentView } from '@/composables/useStudentView'
import { useScreenSize } from '@/utils/composables'

const user = inject('$user')
const { isMobile } = useScreenSize()
const isOpen = ref(!isMobile.value)

watch(isMobile, (mobile) => {
	isOpen.value = !mobile
})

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
