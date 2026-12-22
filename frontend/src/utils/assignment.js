import { Pencil } from 'lucide-vue-next'
import { createApp, h } from 'vue'
import AssignmentBlock from '@/components/AssignmentBlock.vue'
import AssessmentPlugin from '@/components/AssessmentPlugin.vue'
import { usersStore } from '../stores/user'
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
				const { userResource } = usersStore()
				this.assignmentApp?.unmount()
				this.assignmentApp = createApp(AssignmentBlock, {
					assignmentID: assignment,
					submissionName: submission || 'new',
					studentView: this.studentView,
				})
				this.assignmentApp.use(translationPlugin)
				this.assignmentApp.use(router)
				this.assignmentApp.provide('$user', userResource)
				this.assignmentApp.config.errorHandler = (err) => {
					console.error('[lms] in-lesson assignment failed to render', err)
				}
				this.assignmentApp.mount(this.wrapper)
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

	destroy() {
		this.assignmentApp?.unmount()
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
