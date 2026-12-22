<template>
	<div :class="{ 'border rounded-lg overflow-hidden': isMobile }">
		<button
			v-if="isMobile"
			type="button"
			@click="isOpen = !isOpen"
			class="flex w-full items-center justify-between gap-2 p-4 text-start bg-surface-gray-1"
			:class="{ 'border-b': isOpen }"
		>
			<div class="flex items-center gap-2 min-w-0">
				<span class="lucide-circle-help size-4 shrink-0 text-ink-gray-6" />
				<span class="font-semibold text-ink-gray-9 truncate">
					{{ __('Quiz') }}
				</span>
			</div>
			<span
				class="lucide-chevron-down size-4 shrink-0 text-ink-gray-6 transition-transform duration-200"
				:class="{ 'rotate-180': isOpen }"
			/>
		</button>
		<div v-show="!isMobile || isOpen" :class="{ 'p-3': isMobile && isOpen }">
			<Quiz v-if="user.data" :quizName="quiz"></Quiz>
			<div v-else class="border rounded-md text-center py-20">
				<div>
					{{ __('Please login to access the quiz.') }}
				</div>
				<Button @click="redirectToLogin()" class="mt-2">
					<span>
						{{ __('Login') }}
					</span>
				</Button>
			</div>
		</div>
	</div>
</template>
<script setup>
import { inject, ref, watch } from 'vue'
import { Button } from 'frappe-ui'
import Quiz from '@/components/Quiz.vue'
import { useScreenSize } from '@/utils/composables'

const user = inject('$user')
const { isMobile } = useScreenSize()
const isOpen = ref(!isMobile.value)

watch(isMobile, (mobile) => {
	isOpen.value = !mobile
})

const props = defineProps({
	quiz: {
		type: String,
		required: true,
	},
})

const redirectToLogin = () => {
	window.location.href = `/login`
}
</script>
