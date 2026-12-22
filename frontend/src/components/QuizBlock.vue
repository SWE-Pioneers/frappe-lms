<template>
	<div class="border md:border-0 rounded-lg overflow-hidden">
		<button
			type="button"
			@click="mobileExpanded = !mobileExpanded"
			class="flex md:hidden w-full items-center justify-between gap-2 p-4 text-start bg-surface-gray-1"
			:class="{ 'border-b': mobileExpanded }"
		>
			<div class="flex items-center gap-2 min-w-0">
				<span class="lucide-circle-help size-4 shrink-0 text-ink-gray-6" />
				<span class="font-semibold text-ink-gray-9 truncate">
					{{ __('Quiz') }}
				</span>
			</div>
			<span
				class="lucide-chevron-down size-4 shrink-0 text-ink-gray-6 transition-transform"
				:class="{ 'rotate-180': mobileExpanded }"
			/>
		</button>
		<div :class="{ 'hidden md:block p-0': !mobileExpanded, 'p-3 md:p-0': mobileExpanded }">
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
import { inject, ref } from 'vue'
import { Button } from 'frappe-ui'
import Quiz from '@/components/Quiz.vue'

const user = inject('$user')
const mobileExpanded = ref(false)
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
