<template>
	<Dialog
		v-model:open="show"
		:title="__('Attendance for Class - {0}').format(live_class?.title)"
		size="4xl"
	>
		<template #default>
			<div v-if="isStaff" class="space-y-4">
				<div
					v-if="sheet.loading"
					class="py-6 text-center text-sm text-ink-gray-5"
				>
					{{ __('Loading...') }}
				</div>
				<div
					v-else-if="!rows.length"
					class="py-6 text-center text-sm text-ink-gray-5"
				>
					{{ __('No enrolled students found in this batch.') }}
				</div>
				<div v-else class="divide-y text-base">
					<div
						class="grid grid-cols-12 gap-4 text-sm-semibold text-ink-gray-5 pb-2"
					>
						<div class="col-span-6">{{ __('Member') }}</div>
						<div class="col-span-3 text-center">{{ __('Present') }}</div>
						<div class="col-span-3 text-end">{{ __('Duration (min)') }}</div>
					</div>
					<div
						v-for="row in rows"
						:key="row.member"
						class="grid grid-cols-12 gap-4 items-center py-2"
					>
						<div class="col-span-6 flex items-center gap-x-2">
							<Avatar
								:image="row.member_image"
								:label="row.member_name"
								size="lg"
							/>
							<div>
								<div class="font-medium text-ink-gray-9">
									{{ row.member_name }}
								</div>
								<div class="text-xs text-ink-gray-5">
									{{ row.member }}
								</div>
							</div>
						</div>
						<div class="col-span-3 flex justify-center">
							<input
								v-model="row.present"
								type="checkbox"
								class="h-4 w-4 rounded border-outline-gray-3 text-ink-gray-9 cursor-pointer"
							/>
						</div>
						<div class="col-span-3 flex justify-end">
							<input
								v-model.number="row.duration"
								type="number"
								min="0"
								:disabled="!row.present"
								class="w-24 rounded border border-outline-gray-2 px-2 py-1 text-sm text-end bg-surface-white disabled:opacity-50"
							/>
						</div>
					</div>
				</div>
				<div v-if="rows.length" class="flex justify-end pt-2">
					<Button
						variant="solid"
						:loading="saving"
						@click="saveAttendance"
					>
						{{ __('Save Attendance') }}
					</Button>
				</div>
			</div>

			<div v-else>
				<div
					class="grid grid-cols-2 gap-12 text-sm-semibold text-ink-gray-5 pb-2"
				>
					<div>{{ __('Member') }}</div>
					<div class="grid grid-cols-3 gap-20">
						<div>{{ __('Joined at') }}</div>
						<div class="text-center">{{ __('Left at') }}</div>
						<div>{{ __('Attended for') }}</div>
					</div>
				</div>
				<div class="divide-y text-base">
					<component
						:is="participant.member_username ? 'router-link' : 'div'"
						v-for="participant in participants.data"
						:key="participant.name"
						:to="profileRoute(participant.member_username)"
						class="grid grid-cols-2 items-center w-full text-base py-2"
					>
						<div class="flex items-center gap-x-2">
							<Avatar
								:image="participant.member_image"
								:label="participant.member_name"
								size="xl"
							/>
							<div class="space-y-1">
								<div class="font-medium">
									{{ participant.member_name }}
								</div>
								<div>{{ participant.member }}</div>
							</div>
						</div>

						<div class="grid grid-cols-3 gap-20 text-end">
							<div>
								{{
									participant.joined_at
										? dayjs(participant.joined_at).format('HH:mm a')
										: '-'
								}}
							</div>
							<div>
								{{
									participant.left_at
										? dayjs(participant.left_at).format('HH:mm a')
										: '-'
								}}
							</div>
							<div>{{ participant.duration }} {{ __('minutes') }}</div>
						</div>
					</component>
				</div>
			</div>
		</template>
	</Dialog>
</template>
<script setup lang="ts">
import {
	Avatar,
	Button,
	call,
	createListResource,
	createResource,
	Dialog,
	toast,
} from 'frappe-ui'
import { computed, inject, ref, watch } from 'vue'
import { profileRoute } from '@/utils/routes'

const show = defineModel()
const dayjs = inject('$dayjs')
const user = inject('$user') as any
const emit = defineEmits(['saved'])

interface LiveClass {
	name: string
	title: string
}

const props = defineProps<{
	live_class: LiveClass | null
}>()

const isStaff = computed(() =>
	Boolean(
		user?.data?.is_moderator ||
			user?.data?.is_evaluator ||
			user?.data?.is_instructor
	)
)

const rows = ref<any[]>([])
const saving = ref(false)

const sheet = createResource({
	url: 'lms.lms.api.get_live_class_attendance_sheet',
	params: {
		live_class: props.live_class?.name,
	},
	auto: isStaff.value && Boolean(props.live_class?.name),
	onSuccess(data: any) {
		rows.value = (data?.students || []).map((s: any) => ({ ...s }))
	},
})

const participants = createListResource({
	doctype: 'LMS Live Class Participant',
	filters: {
		live_class: props.live_class?.name,
	},
	fields: [
		'name',
		'member',
		'member_name',
		'member_image',
		'member_username',
		'joined_at',
		'left_at',
		'duration',
	],
	auto: !isStaff.value && Boolean(props.live_class?.name),
})

watch(
	() => props.live_class?.name,
	(name) => {
		if (!name) return
		if (isStaff.value) {
			sheet.update({ params: { live_class: name } })
			sheet.reload()
		} else {
			participants.update({ filters: { live_class: name } })
			participants.reload()
		}
	}
)

const saveAttendance = () => {
	if (!props.live_class?.name) return
	saving.value = true
	call('lms.lms.api.save_live_class_attendance', {
		live_class: props.live_class.name,
		records: rows.value.map((r) => ({
			member: r.member,
			present: r.present ? 1 : 0,
			duration: r.duration || 0,
		})),
	})
		.then(() => {
			toast.success(__('Attendance saved'))
			emit('saved')
			show.value = false
		})
		.catch((err: any) => {
			toast.error(err?.messages?.[0] || __('Failed to save attendance'))
		})
		.finally(() => {
			saving.value = false
		})
}
</script>
