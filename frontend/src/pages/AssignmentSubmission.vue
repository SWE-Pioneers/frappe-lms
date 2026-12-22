<template>
	<header
		v-if="!fromLesson"
		class="flex items-center justify-between gap-2 sticky top-0 z-10 border-b bg-surface-base px-3 py-2.5 sm:px-5"
	>
		<Breadcrumbs :items="breadcrumbs" />
		<div v-if="prevSubmission || nextSubmission" class="flex items-center gap-2 shrink-0">
			<Button
				:disabled="!prevSubmission"
				@click="goToSubmission(prevSubmission)"
			>
				<template #prefix>
					<span class="lucide-chevron-left size-4 rtl:rotate-180" />
				</template>
				<span>{{ __('Previous') }}</span>
			</Button>
			<Button
				:disabled="!nextSubmission"
				@click="goToSubmission(nextSubmission)"
			>
				<span>{{ __('Next') }}</span>
				<template #suffix>
					<span class="lucide-chevron-right size-4 rtl:rotate-180" />
				</template>
			</Button>
		</div>
	</header>
	<div class="overflow-hidden h-[calc(100vh-3.2rem)]">
		<Assignment
			:key="submissionName"
			:assignmentID="assignmentID"
			:submissionName="submissionName"
			:showTitle="!fromLesson"
		/>
	</div>
</template>
<script setup>
import { Breadcrumbs, Button, createResource, usePageMeta } from 'frappe-ui'
import { computed, inject, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { sessionStore } from '../stores/session'
import Assignment from '@/components/Assignment.vue'
import { provideStudentView } from '@/composables/useStudentView'

const user = inject('$user')
const fromLesson = ref(false)
const { brand } = sessionStore()
const route = useRoute()
const router = useRouter()

const studentView = ref(
	new URLSearchParams(window.location.search).get('studentView') === '1'
)
provideStudentView(user, () => studentView.value)

const props = defineProps({
	assignmentID: {
		type: String,
		required: true,
	},
	submissionName: {
		type: String,
		default: 'new',
	},
})

const title = createResource({
	url: 'frappe.client.get_value',
	params: {
		doctype: 'LMS Assignment',
		fieldname: 'title',
		filters: {
			name: props.assignmentID,
		},
	},
	auto: true,
})

const isRecentMode = computed(() => route.query.recent === '1')

const submissionNavList = createResource({
	url: 'frappe.client.get_list',
	makeParams() {
		return {
			doctype: 'LMS Assignment Submission',
			fields: ['name', 'assignment'],
			filters: isRecentMode.value ? {} : { assignment: props.assignmentID },
			order_by: 'creation desc',
			limit_page_length: 200,
		}
	},
	auto: true,
})

const currentIndex = computed(() => {
	const rows = submissionNavList.data || []
	return rows.findIndex((r) => r.name === props.submissionName)
})

const prevSubmission = computed(() => {
	const rows = submissionNavList.data || []
	if (currentIndex.value <= 0) return null
	return rows[currentIndex.value - 1]
})

const nextSubmission = computed(() => {
	const rows = submissionNavList.data || []
	if (currentIndex.value < 0 || currentIndex.value >= rows.length - 1) return null
	return rows[currentIndex.value + 1]
})

const goToSubmission = (row) => {
	if (!row) return
	router.push({
		name: 'AssignmentSubmission',
		params: {
			assignmentID: row.assignment || props.assignmentID,
			submissionName: row.name,
		},
		query: isRecentMode.value ? { recent: '1' } : {},
	})
}

onMounted(() => {
	if (!user.data) {
		window.location.href = '/login'
	}

	if (new URLSearchParams(window.location.search).get('fromLesson')) {
		fromLesson.value = true
	}
})

const breadcrumbs = computed(() => {
	let crumbs = [
		{
			label: __('Submissions'),
			route: { name: 'AssignmentSubmissionList', params: { assignmentID: props.assignmentID } },
		},
		{
			label: title.data?.title,
			route: {
				name: 'AssignmentSubmission',
				params: {
					assignmentID: props.assignmentID,
				},
			},
		},
	]
	return crumbs
})

usePageMeta(() => {
	return {
		title: title.data?.title,
		icon: brand.favicon,
	}
})
</script>
