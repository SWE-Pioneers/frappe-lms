<template>
	<div class="flex flex-col h-full">
		<div
			v-if="route.params.doctype"
			class="flex flex-wrap items-center justify-between gap-3 px-5 py-3 border-b bg-surface-gray-1"
		>
			<div class="text-sm text-ink-gray-7">
				{{ __('Download predefined template with field types, allowed options, and examples:') }}
			</div>
			<div class="flex flex-wrap items-center gap-2">
				<a
					:href="templateUrl('CSV')"
					class="inline-flex items-center gap-1.5 rounded border border-outline-gray-2 bg-surface-white px-3 py-1.5 text-sm font-medium text-ink-gray-9 hover:bg-surface-gray-2"
				>
					<span class="lucide-download size-3.5" />
					{{ __('CSV (with Hints)') }}
				</a>
				<a
					:href="templateUrl('XLSX')"
					class="inline-flex items-center gap-1.5 rounded border border-outline-gray-2 bg-surface-white px-3 py-1.5 text-sm font-medium text-ink-gray-9 hover:bg-surface-gray-2"
				>
					<span class="lucide-download size-3.5" />
					{{ __('Excel (.xlsx)') }}
				</a>
				<a
					:href="templateUrl('ODS')"
					class="inline-flex items-center gap-1.5 rounded border border-outline-gray-2 bg-surface-white px-3 py-1.5 text-sm font-medium text-ink-gray-9 hover:bg-surface-gray-2"
				>
					<span class="lucide-download size-3.5" />
					{{ __('OpenDocument (.ods)') }}
				</a>
			</div>
		</div>
		<DataImport
			:doctype="route.params.doctype"
			:importName="route.params.importName"
			:doctypeMap="doctypeMap"
		/>
	</div>
</template>
<script setup lang="ts">
import { usePageMeta } from 'frappe-ui'
import { DataImport } from 'frappe-ui/frappe'
import { sessionStore } from '../stores/session'
import { useRoute, useRouter } from 'vue-router'
import { inject, onMounted } from 'vue'

const { brand } = sessionStore()
const route = useRoute()
const router = useRouter()
const user = inject<any>('$user')

onMounted(() => {
	if (!user.data?.is_moderator) {
		router.push({
			name: 'Courses',
		})
	}
})

const templateUrl = (fileType: 'CSV' | 'XLSX' | 'ODS') => {
	const doctype = String(route.params.doctype || '')
	return `/api/method/lms.lms.data_import_templates.download_template?doctype=${encodeURIComponent(
		doctype
	)}&export_records=blank_template&file_type=${fileType}&with_hints=1`
}

const doctypeMap = {
	'LMS Course': {
		title: 'Courses',
		listRoute: '/courses',
		pageRoute: `/courses/docname`,
	},
	'LMS Batch': {
		title: 'Batches',
		listRoute: '/batches',
	},
	'LMS Category': {
		title: 'Categories',
		listRoute: '/lms',
	},
}

usePageMeta(() => {
	return {
		title: __('Data Import'),
		icon: brand.favicon,
	}
})
</script>
