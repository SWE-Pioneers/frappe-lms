import { Pencil } from 'lucide-vue-next'
import { createApp, h } from 'vue'
import AssessmentPlugin from '@/components/AssessmentPlugin.vue'
import translationPlugin from '../translation'
import { call } from 'frappe-ui'
import router from '@/router'
import { getLmsRoute } from '@/utils/basePath'

export class Assignment {
	constructor({ data, api, readOnly, config }) {
		this.data = data
		this.readOnly = readOnly
		this.studentView = Boolean(config?.studentView)
	}

	static get toolbox() {
		const app = createApp({
			render: () =>
				h(Pencil, { size: 18, strokeWidth: 1.5, color: 'black' }),
		})

		const div = document.createElement('div')
		app.mount(div)

		return {
			title: __('Assignment'),
			icon: div.innerHTML,
		}
	}

	static get isReadOnlySupported() {
		return true
	}

	render() {
		this.wrapper = document.createElement('div')
		if (Object.keys(this.data).length) {
			this.renderAssignment(this.data.assignment)
		} else {
			this.renderAssignmentModal()
		}
		return this.wrapper
	}

	renderAssignment(assignment) {
		if (this.readOnly) {
			const renderSubmission = (submission) => {
				// The iframe is its own app instance, so Student View has to
				// travel in the URL rather than through provide/inject.
				const studentView = this.studentView ? '&studentView=1' : ''
				const submissionPath = getLmsRoute(
					`assignment-submission/${assignment}/${
						submission || 'new'
					}?fromLesson=1${studentView}`
				)
				this.wrapper.innerHTML = `
					<div class="border md:border-0 rounded-lg overflow-hidden mb-4">
						<button
							type="button"
							data-hw-toggle="1"
							class="flex md:hidden w-full items-center justify-between gap-2 p-4 text-start bg-surface-gray-1"
						>
							<span class="font-semibold text-ink-gray-9">${__('Assignment')}</span>
							<span class="text-ink-gray-6 transition-transform" data-hw-chevron="1">▾</span>
						</button>
						<div data-hw-body="1" class="hidden md:block">
							<iframe src="${submissionPath}" class="w-full h-[500px]"></iframe>
						</div>
					</div>
				`
				const btn = this.wrapper.querySelector('[data-hw-toggle]')
				const body = this.wrapper.querySelector('[data-hw-body]')
				const chevron = this.wrapper.querySelector('[data-hw-chevron]')
				if (btn && body) {
					btn.addEventListener('click', () => {
						const isHidden = body.classList.contains('hidden')
						body.classList.toggle('hidden', !isHidden)
						btn.classList.toggle('border-b', isHidden)
						if (chevron) chevron.style.transform = isHidden ? 'rotate(180deg)' : ''
					})
				}
			}
			call('lms.lms.api.get_own_assignment_submission', {
				assignment: assignment,
			})
				.then(renderSubmission)
				.catch(() => renderSubmission('new'))
			return
		}
		call('frappe.client.get_value', {
			doctype: 'LMS Assignment',
			filters: {
				name: assignment,
			},
			fieldname: ['title'],
		}).then((data) => {
			this.wrapper.innerHTML = `<div class='border rounded-md p-4 text-center bg-surface-sidebar mb-4'>
				<span class="font-medium">
					Assignment: ${data.title}
				</span>
			</div>`
			return
		})
	}

	renderAssignmentModal() {
		if (this.readOnly) {
			return
		}
		const app = createApp(AssessmentPlugin, {
			type: 'assignment',
			onAddition: (assignment) => {
				this.data.assignment = assignment
				this.renderAssignment(assignment)
			},
		})
		app.use(translationPlugin)
		app.use(router)
		app.mount(this.wrapper)
	}

	save() {
		if (Object.keys(this.data).length === 0) return {}
		return {
			assignment: this.data.assignment,
		}
	}
}
