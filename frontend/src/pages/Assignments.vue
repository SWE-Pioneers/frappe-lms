<template>
	<ListPage
		:breadcrumbs="breadcrumbs"
		:title="
			activeTab === 'recent'
				? __('{0} Submissions').format(recentTotal)
				: __('{0} Assignments').format(totalAssignments.data || 0)
		"
		layout="list"
		:columns="activeTab === 'recent' ? recentColumns : assignmentColumns"
		:rows="activeTab === 'recent' ? recentRows : assignments.data || []"
		:list-options="activeTab === 'recent' ? recentListOptions : listOptions"
		:total-count="activeTab === 'recent' ? recentTotal : totalAssignments.data ?? 0"
		:loading="activeTab === 'recent' ? recentSubmissions.loading : assignments.list.loading"
		:has-next-page="activeTab === 'recent' ? false : assignments.hasNextPage"
		v-model:page-length="pageLength"
		:empty-name="activeTab === 'recent' ? 'Submissions' : 'Assignments'"
		empty-icon="lucide-clipboard-list"
		@load-more="activeTab === 'assignments' && assignments.next()"
	>
		<template #actions>
			<div class="flex flex-wrap items-center gap-2">
				<TabButtons
					:options="[
						{ label: __('Recently Submitted'), value: 'recent' },
						{ label: __('Assignments'), value: 'assignments' },
					]"
					v-model="activeTab"
				/>
				<Button
					v-if="!readOnlyMode && activeTab === 'assignments'"
					variant="solid"
					@click="
						() => {
							assignmentID = 'new'
							showAssignmentForm = true
						}
					"
				>
					<template #prefix>
						<span class="lucide-plus size-4" />
					</template>
					{{ __('Create') }}
				</Button>
			</div>
		</template>

		<template #filters>
			<template v-if="activeTab === 'recent'">
				<FormControl
					type="text"
					v-model="studentFilter"
					:placeholder="__('Search student...')"
					:aria-label="__('Student')"
				>
					<template #prefix>
						<span class="lucide-search size-4 text-ink-gray-5" />
					</template>
				</FormControl>
				<Select
					v-model="courseFilter"
					:options="courseOptions"
					:placeholder="__('Course')"
				/>
				<Select
					v-model="programFilter"
					:options="programOptions"
					:placeholder="__('Program')"
				/>
				<Select
					v-model="pricingFilter"
					:options="pricingOptions"
					:placeholder="__('Pricing')"
				/>
				<Select
					v-model="statusFilter"
					:options="statusOptions"
					:placeholder="__('Status')"
				/>
			</template>
			<template v-else>
				<FormControl
					type="text"
					v-model="titleFilter"
					:placeholder="__('Search')"
					:aria-label="__('Search')"
				>
					<template #prefix>
						<span class="lucide-search size-4 text-ink-gray-5" />
					</template>
				</FormControl>
				<Select
					v-model="typeFilter"
					:options="assignmentTypes"
					:placeholder="__('Type')"
				/>
			</template>
		</template>

		<template #cell="{ column, value }">
			<div v-if="column.key == 'status' && activeTab === 'recent'">
				<Badge
					:theme="
						value === 'Pass' ? 'green' : value === 'Fail' ? 'red' : 'blue'
					"
				>
					{{ __(value) }}
				</Badge>
			</div>
			<div v-else-if="column.key == 'pricing_label' && activeTab === 'recent'">
				<Badge :theme="value === __('Paid') ? 'amber' : 'gray'">
					{{ value }}
				</Badge>
			</div>
			<div
				v-else-if="column.key == 'modified' || column.key == 'creation_label'"
				class="text-sm text-ink-gray-5"
			>
				{{ value }}
			</div>
			<div v-else>{{ value }}</div>
		</template>

		<template #selection-actions="{ unselectAll, selections }">
			<Button
				v-if="activeTab === 'assignments'"
				variant="ghost"
				:label="__('Delete')"
				@click="deleteAssignment(selections, unselectAll)"
			>
				<span class="lucide-trash-2 h-4 w-4" />
			</Button>
		</template>
	</ListPage>

	<AssignmentForm
		v-model="showAssignmentForm"
		v-model:assignments="assignments"
		:assignmentID="assignmentID"
	/>
</template>
<script setup>
import {
	Badge,
	Button,
	createListResource,
	createResource,
	FormControl,
	TabButtons,
	toast,
	usePageMeta,
} from 'frappe-ui'
import ListPage from '@/components/Layouts/ListPage.vue'
import Select from '@/components/Controls/Select.vue'
import { computed, inject, onMounted, ref, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { sessionStore } from '../stores/session'
import AssignmentForm from '@/components/Modals/AssignmentForm.vue'
import { timeAgo } from '@/utils'

const user = inject('$user')
const dayjs = inject('$dayjs')
const activeTab = ref('recent')
const titleFilter = ref('')
const typeFilter = ref('')
const studentFilter = ref('')
const courseFilter = ref('')
const programFilter = ref('')
const pricingFilter = ref('')
const statusFilter = ref('')
const showAssignmentForm = ref(false)
const assignmentID = ref('new')
const { brand } = sessionStore()
const router = useRouter()
const route = useRoute()
const readOnlyMode = window.read_only_mode

onMounted(() => {
	if (!user.data?.is_moderator && !user.data?.is_instructor) {
		router.push({ name: 'Courses' })
	}
	if (route.query.new === 'true') {
		activeTab.value = 'assignments'
		assignmentID.value = 'new'
		showAssignmentForm.value = true
	}
	if (route.query.tab === 'assignments') {
		activeTab.value = 'assignments'
	}
	titleFilter.value = router.currentRoute.value.query.title || ''
	typeFilter.value = router.currentRoute.value.query.type || ''
})

const recentSubmissions = createResource({
	url: 'lms.lms.api.get_recent_assignment_submissions',
	makeParams() {
		return {
			student: studentFilter.value || undefined,
			course: courseFilter.value || undefined,
			program: programFilter.value || undefined,
			pricing: pricingFilter.value || undefined,
			status: statusFilter.value || undefined,
			limit: 100,
		}
	},
	auto: true,
})

watch([studentFilter, courseFilter, programFilter, pricingFilter, statusFilter], () => {
	recentSubmissions.reload()
})

const recentRows = computed(() =>
	(recentSubmissions.data?.submissions || []).map((row) => ({
		...row,
		member_label: row.member_name || row.member,
		creation_label: timeAgo(row.creation),
	}))
)
const recentTotal = computed(() => recentSubmissions.data?.total || 0)

const courseOptions = computed(() => [
	{ label: __('All Courses'), value: '' },
	...(recentSubmissions.data?.courses || []),
])

const programOptions = computed(() => [
	{ label: __('All Programs'), value: '' },
	...(recentSubmissions.data?.programs || []),
])

const pricingOptions = computed(() => [
	{ label: __('Pricing'), value: '' },
	{ label: __('Paid'), value: 'paid' },
	{ label: __('Free'), value: 'free' },
])

const statusOptions = computed(() => [
	{ label: __('All Statuses'), value: '' },
	{ label: __('Not Graded'), value: 'Not Graded' },
	{ label: __('Pass'), value: 'Pass' },
	{ label: __('Fail'), value: 'Fail' },
])

const recentListOptions = computed(() => ({
	showTooltip: false,
	selectable: false,
	onRowClick: (row) => {
		router.push({
			name: 'AssignmentSubmission',
			params: {
				assignmentID: row.assignment,
				submissionName: row.name,
			},
			query: { recent: '1' },
		})
	},
}))

const recentColumns = computed(() => [
	{
		label: __('Student'),
		key: 'member_label',
		width: 1,
		icon: 'lucide-user',
	},
	{
		label: __('Assignment'),
		key: 'assignment_title',
		width: 1.5,
		icon: 'lucide-file-text',
	},
	{
		label: __('Course'),
		key: 'course_title',
		width: 1,
		icon: 'lucide-book-open',
	},
	{
		label: __('Pricing'),
		key: 'pricing_label',
		width: 0.7,
	},
	{
		label: __('Status'),
		key: 'status',
		width: 0.8,
	},
	{
		label: __('Submitted'),
		key: 'creation_label',
		width: 0.8,
		align: 'right',
	},
])

watch([titleFilter, typeFilter], () => {
	router.push({
		query: {
			title: titleFilter.value,
			type: typeFilter.value,
		},
	})
	reloadAssignments()
	totalAssignments.update({
		filters: assignmentFilter.value,
	})
	totalAssignments.reload()
})

const reloadAssignments = () => {
	assignments.update({
		filters: assignmentFilter.value,
	})
	assignments.reload()
}

const assignmentFilter = computed(() => {
	let filters = {}
	if (titleFilter.value) {
		filters.title = ['like', `%${titleFilter.value}%`]
	}
	if (typeFilter.value && typeFilter.value.trim() !== '') {
		filters.type = typeFilter.value
	}
	return filters
})

const assignments = createListResource({
	doctype: 'LMS Assignment',
	fields: ['name', 'title', 'type', 'modified', 'question', 'course'],
	orderBy: 'modified desc',
	cache: ['assignments'],
	pageLength: 24,
	transform(data) {
		return data.map((row) => {
			return {
				...row,
				modified: dayjs(row.modified).format('DD MMM YYYY'),
			}
		})
	},
})

const pageLength = computed({
	get: () => assignments.pageLength,
	set: (value) => {
		assignments.update({ pageLength: value, start: 0 })
		assignments.reload()
	},
})

const listOptions = computed(() => ({
	showTooltip: false,
	selectable: true,
	onRowClick: (row) => {
		if (readOnlyMode) return
		assignmentID.value = row.name
		showAssignmentForm.value = true
	},
}))

const totalAssignments = createResource({
	url: 'frappe.client.get_count',
	params: {
		doctype: 'LMS Assignment',
		filters: assignmentFilter.value,
	},
	auto: true,
	cache: ['assignments_count', user.data?.name],
	onError(err) {
		toast.error(err.messages?.[0] || err)
		console.error(err)
	},
})

const assignmentColumns = computed(() => {
	return [
		{
			label: __('Title'),
			key: 'title',
			width: 1,
			icon: 'lucide-file-text',
		},
		{
			label: __('Type'),
			key: 'type',
			width: 1,
			align: 'left',
		},
		{
			label: __('Modified'),
			key: 'modified',
			width: 1,
			align: 'right',
		},
	]
})

const deleteAssignment = (selections, unselectAll) => {
	let selected = Array.from(selections)
	selected.forEach((name) => {
		assignments.delete.submit(name, {
			onSuccess() {
				reloadAssignments()
				unselectAll()
				toast.success(__('Assignments deleted successfully.'))
			},
		})
	})
}

const assignmentTypes = computed(() => {
	return [
		{ label: '', value: '' },
		{ label: 'Document', value: 'Document' },
		{ label: 'PDF', value: 'PDF' },
		{ label: 'URL', value: 'URL' },
		{ label: 'Image', value: 'Image' },
		{ label: 'Text', value: 'Text' },
	]
})

const breadcrumbs = computed(() => {
	return [
		{
			label: __('Assignments'),
			route: { name: 'Assignments' },
		},
	]
})

usePageMeta(() => {
	return {
		title: __('Assignments'),
		icon: brand.favicon,
	}
})
</script>
