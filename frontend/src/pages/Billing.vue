<template>
	<div class="">
		<header
			class="sticky top-0 z-10 flex items-center justify-between border-b bg-surface-base px-3 py-2.5 sm:px-5"
		>
			<Breadcrumbs
				class="h-7"
				:items="[{ label: __('Billing Details'), route: { name: 'Billing' } }]"
			/>
		</header>
		<div
			v-if="access.data?.access && orderSummary.data"
			class="pt-5 pb-10 mx-5"
		>
			<div class="flex flex-col lg:flex-row justify-between">
				<div class="flex flex-col lg:order-last mb-10 lg:mt-10 lg:w-1/4">
					<div class="h-fit bg-surface-gray-2 rounded-md p-5 space-y-4">
						<div class="space-y-1">
							<div class="text-ink-gray-5 uppercase text-xs">
								{{ __('Payment for ') }} {{ type }}:
							</div>
							<div class="leading-5 text-ink-gray-9">
								{{ orderSummary.data.title }}
							</div>
						</div>
						<div
							v-if="
								orderSummary.data.gst_applied ||
								orderSummary.data.discount_amount
							"
							class="space-y-1"
						>
							<div class="text-ink-gray-5 uppercase text-xs">
								{{ __('Original Amount') }}:
							</div>
							<div class="text-ink-gray-9">
								{{ orderSummary.data.original_amount_formatted }}
							</div>
						</div>
						<div v-if="orderSummary.data.discount_amount" class="space-y-1">
							<div class="text-ink-gray-5">{{ __('Discount') }}:</div>
							<div>- {{ orderSummary.data.discount_amount_formatted }}</div>
						</div>
						<div v-if="orderSummary.data.gst_applied" class="space-y-1">
							<div class="text-ink-gray-5 uppercase text-xs">
								{{ __('GST Amount') }}:
							</div>
							<div class="text-ink-gray-9">
								{{ orderSummary.data.gst_amount_formatted }}
							</div>
						</div>
						<div class="space-y-1 border-t border-outline-gray-3 pt-4 mt-2">
							<div class="uppercase text-ink-gray-5 text-xs">
								{{ __('Total') }}:
							</div>
							<div class="font-bold text-ink-gray-9">
								{{ orderSummary.data.total_amount_formatted }}
							</div>
						</div>
					</div>

					<div class="bg-surface-gray-2 rounded-md p-4 space-y-2 my-5">
						<span class="text-ink-gray-5 uppercase text-xs">
							{{ __('Enter a Coupon Code') }}:
						</span>
						<div class="flex items-center gap-x-2">
							<FormControl
								v-model="appliedCoupon"
								:disabled="orderSummary.data.discount_amount > 0"
								:aria-label="__('Coupon Code')"
								@input="appliedCoupon = $event.target.value.toUpperCase()"
								@keydown.enter="applyCouponCode"
								placeholder="COUPON2025"
								autocomplete="off"
								class="flex-1 [&_input]:bg-surface-base"
							/>
							<Button
								v-if="!orderSummary.data.discount_amount"
								@click="applyCouponCode"
								variant="outline"
							>
								{{ __('Apply') }}
							</Button>
							<Button
								v-if="orderSummary.data.discount_amount"
								:label="__('Remove coupon')"
								@click="removeCoupon"
								variant="outline"
							>
								<template #icon>
									<span class="lucide-x size-4" />
								</template>
							</Button>
						</div>
					</div>

					<p
						class="bg-surface-amber-2 text-ink-amber-5 text-sm leading-5 p-2 rounded-md"
					>
						{{
							__(
								'Please ensure that the billing name you enter is correct, as it will be used on your invoice.'
							)
						}}
					</p>
				</div>

				<div class="flex-1 lg:me-10">
					<div class="mb-5">
						<h2 class="text-lg-semibold text-ink-gray-9">
							{{ __('Address') }}
						</h2>
					</div>
					<div class="grid grid-cols-1 md:grid-cols-2 gap-5">
						<div class="space-y-4">
							<FormControl
								:label="__('Billing Name')"
								v-model="billingDetails.billing_name"
								:required="!!fieldMeta.billing_name?.reqd"
							/>
							<FormControl
								:label="__('Address Line 1')"
								v-model="billingDetails.address_line1"
								:required="!!fieldMeta.address_line1?.reqd"
							/>
							<FormControl
								:label="__('Address Line 2')"
								v-model="billingDetails.address_line2"
								:required="!!fieldMeta.address_line2?.reqd"
							/>
							<FormControl
								:label="__('City')"
								v-model="billingDetails.city"
								:required="!!fieldMeta.city?.reqd"
							/>
							<Combobox
								v-if="billingDetails.country == 'India'"
								:label="__('State/Province')"
								v-model="billingDetails.state"
								:options="INDIAN_STATE_OPTIONS"
								:placeholder="__('Select a state')"
								:required="!!fieldMeta.state?.reqd"
							/>
							<FormControl
								v-else
								:label="__('State/Province')"
								v-model="billingDetails.state"
								:required="!!fieldMeta.state?.reqd"
							/>
						</div>
						<div class="space-y-4">
							<Link
								doctype="Country"
								:value="billingDetails.country"
								@change="(option) => changeCurrency(option)"
								:label="__('Country')"
								:required="!!fieldMeta.country?.reqd"
							/>
							<FormControl
								:label="__('Postal Code')"
								v-model="billingDetails.pincode"
								:required="!!fieldMeta.pincode?.reqd"
							/>
							<FormControl
								:label="__('Phone Number')"
								v-model="billingDetails.phone"
								:required="!!fieldMeta.phone?.reqd"
							/>
							<Link
								doctype="LMS Source"
								:value="billingDetails.source"
								@change="(option) => (billingDetails.source = option)"
								:label="__('Where did you hear about us?')"
								:required="!!fieldMeta.source?.reqd"
							/>
							<FormControl
								v-if="billingDetails.country == 'India'"
								:label="__('GST Number')"
								v-model="billingDetails.gstin"
								:required="!!fieldMeta.gstin?.reqd"
							/>
							<FormControl
								v-if="billingDetails.country == 'India'"
								:label="__('PAN Number')"
								v-model="billingDetails.pan"
								:required="!!fieldMeta.pan?.reqd"
							/>
						</div>
					</div>
					<div
						v-if="!isZeroAmount"
						class="border-t pt-4 mt-8 space-y-3"
					>
						<div class="text-ink-gray-5 uppercase text-xs">
							{{ __('Payment method') }}
						</div>
						<div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
							<label
								v-for="choice in paymentChoices"
								:key="choice.key"
								class="flex items-center gap-x-3 rounded-md border p-3 cursor-pointer"
								:class="
									selectedChoiceKey == choice.key
										? 'border-outline-gray-4 bg-surface-gray-2'
										: 'border-outline-gray-2'
								"
							>
								<input
									type="radio"
									name="payment_gateway"
									:value="choice.key"
									v-model="selectedChoiceKey"
									class="cursor-pointer"
								/>
								<span class="text-sm text-ink-gray-9">
									{{ choice.label }}
								</span>
							</label>
						</div>
						<div v-if="selectedChoice?.needsMobile" class="pt-2 max-w-sm">
							<FormControl
								:label="__('Libyan Mobile Number (for OTP)')"
								v-model="plutuMobile"
								placeholder="091XXXXXXX"
								:required="true"
							/>
						</div>
						<div
							v-if="selectedChoice?.gateway === 'OnePay'"
							class="pt-2 grid grid-cols-1 sm:grid-cols-2 gap-3"
						>
							<div>
								<label class="block text-xs text-ink-gray-6 mb-1">{{ __('Bank / Institution') }}</label>
								<select
									v-model="onepayInstitutionId"
									class="w-full rounded-md border border-outline-gray-2 px-3 py-1.5 text-sm bg-surface-white"
								>
									<option value="">{{ __('Select your bank') }}</option>
									<option
										v-for="inst in onepayInstitutions.data || []"
										:key="inst.id"
										:value="inst.id"
									>
										{{ inst.name }}
									</option>
								</select>
							</div>
							<FormControl
								:label="__('OnePay Phone / Customer ID')"
								v-model="onepayCustomerIdentifier"
								placeholder="091XXXXXXX"
								:required="true"
							/>
						</div>
						<div
							v-if="selectedChoiceKey === 'lypay_manual'"
							class="rounded-md border border-outline-gray-2 p-4 space-y-3 bg-surface-gray-1"
						>
							<div class="text-sm font-medium text-ink-gray-9">
								{{ __('LyPay Bank Transfer (0% Gateway Fee)') }}
							</div>
							<div class="text-sm text-ink-gray-7 space-y-1">
								<div>
									<span class="font-medium">{{ __('IBAN') }}:</span>
									<span class="font-mono select-all">
										{{ lypayManual.data?.iban || __('Pending IBAN setup — contact administrator') }}
									</span>
								</div>
								<div v-if="lypayManual.data?.account_name">
									<span class="font-medium">{{ __('Account Name') }}:</span>
									<span>{{ lypayManual.data.account_name }}</span>
								</div>
								<div v-if="orderSummary.data">
									<span class="font-medium">{{ __('Amount to Transfer') }}:</span>
									<span>{{ orderSummary.data.total_amount }} {{ orderSummary.data.currency }}</span>
								</div>
							</div>
							<div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
								<FormControl
									:label="__('Transfer Reference / Transaction ID')"
									v-model="lypayTransferRef"
									placeholder="e.g. LYP-123456"
									:required="true"
								/>
								<FormControl
									:label="__('Sender Name (Optional)')"
									v-model="lypaySenderName"
								/>
							</div>
							<div
								v-if="lypayFeedback"
								class="text-sm text-ink-green-7 font-medium"
							>
								{{ lypayFeedback }}
							</div>
						</div>
						<div
							v-if="selectedChoiceKey === 'unsupported'"
							class="rounded-md border border-outline-gray-2 p-4 space-y-3 bg-surface-gray-1"
						>
							<div class="text-sm text-ink-gray-7">
								{{ __('Tell us which payment method you prefer. We will record your request and notify our team.') }}
							</div>
							<div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
								<FormControl
									:label="__('Preferred Payment Method')"
									v-model="requestedMethodName"
									placeholder="PayPal, Wise, Bank Transfer..."
									:required="true"
								/>
								<FormControl
									:label="__('Notes (Optional)')"
									v-model="requestedMethodNotes"
								/>
							</div>
							<div
								v-if="unsupportedFeedback"
								class="text-sm text-ink-green-7 font-medium"
							>
								{{ unsupportedFeedback }}
							</div>
						</div>
					</div>
					<div
						class="flex flex-col lg:flex-row items-start lg:items-center justify-between border-t pt-4 mt-8 space-y-4 lg:space-y-0"
					>
						<div>
							<FormControl
								:label="
									__(
										'I consent to my personal information being stored for invoicing'
									)
								"
								type="checkbox"
								class="leading-6"
								v-model="billingDetails.member_consent"
							/>
							<div
								v-if="showConsentWarning"
								class="mt-1 text-xs text-ink-red-6"
							>
								{{
									__('Please provide your consent to proceed with the payment')
								}}
							</div>
						</div>
						<Button
							variant="solid"
							size="md"
							class="ms-auto"
							@click="generatePaymentLink()"
						>
							{{
								isZeroAmount
									? __('Enroll for Free')
									: selectedChoiceKey === 'lypay_manual'
										? __('Confirm LyPay Transfer')
										: selectedChoiceKey === 'unsupported'
											? __('Submit Payment Request')
											: __('Proceed to Payment')
							}}
						</Button>
					</div>
				</div>
			</div>
		</div>
		<div v-else-if="access.data?.message">
			<NotPermitted
				:text="access.data.message"
				:buttonLabel="type == 'course' ? 'Checkout Course' : 'Checkout Batch'"
				:buttonLink="
					type == 'course'
						? getLmsRoute(`courses/${name}`)
						: getLmsRoute(`batches/${name}`)
				"
			/>
		</div>
		<div v-else-if="!user.data?.name">
			<NotPermitted
				text="Please login to access this page."
				:buttonLink="`/login?redirect-to=${getLmsRoute(
					`billing/${type}/${name}`
				)}`"
			/>
		</div>
	</div>
</template>
<script setup>
import {
	Button,
	Combobox,
	createResource,
	FormControl,
	Breadcrumbs,
	usePageMeta,
	toast,
	call,
} from 'frappe-ui'
import { reactive, inject, onMounted, computed, ref, watch } from 'vue'
import { sessionStore } from '../stores/session'
import Link from '@/components/Controls/Link.vue'
import NotPermitted from '@/components/NotPermitted.vue'
import { useTelemetry } from 'frappe-ui/frappe'
import { getLmsRoute } from '@/utils/basePath'
import {
	INDIAN_STATE_OPTIONS,
	canonicalIndianState,
} from '@/utils/indianStates'

const user = inject('$user')
const { brand } = sessionStore()
const showConsentWarning = ref(false)
const { capture } = useTelemetry()

onMounted(() => {
	if (user.data?.name) {
		access.submit()
	}
})

const props = defineProps({
	type: {
		type: String,
		required: true,
	},
	name: {
		type: String,
		required: true,
	},
})

const access = createResource({
	url: 'lms.lms.api.validate_billing_access',
	params: {
		billing_type: props.type,
		name: props.name,
	},
	onSuccess(data) {
		Object.assign(fieldMeta, data.billing_field_meta || {})
		setBillingDetails(data.address)
		orderSummary.submit()
	},
})

const orderSummary = createResource({
	url: 'lms.lms.utils.get_order_summary',
	makeParams(values) {
		return {
			doctype: props.type == 'batch' ? 'LMS Batch' : 'LMS Course',
			docname: props.name,
			country: selectedChoice.value?.isLibyanOnly ? 'Libya' : billingDetails.country,
			coupon: appliedCoupon.value,
		}
	},
	onError(err) {
		showError(err)
	},
})

const appliedCoupon = ref(null)
const billingDetails = reactive({})
const fieldMeta = reactive({})

const getDefault = (fieldname) => fieldMeta[fieldname]?.default || ''

const setBillingDetails = (data) => {
	billingDetails.billing_name = data?.billing_name || getDefault('billing_name')
	billingDetails.address_line1 =
		data?.address_line1 || getDefault('address_line1')
	billingDetails.address_line2 =
		data?.address_line2 || getDefault('address_line2')
	billingDetails.city = data?.city || getDefault('city')
	billingDetails.state = data?.state || getDefault('state')
	billingDetails.country = data?.country || getDefault('country')
	billingDetails.pincode = data?.pincode || getDefault('pincode')
	billingDetails.phone = data?.phone || getDefault('phone')
	billingDetails.source = data?.source || getDefault('source')
	billingDetails.gstin = data?.gstin || getDefault('gstin')
	billingDetails.pan = data?.pan || getDefault('pan')
	normalizeState()
}

// Addresses saved before the dropdown existed hold free text ("GUJARAT"), which
// matches no option and would look unselected. Anything unrecognised is left
// alone so validation can report it.
const normalizeState = () => {
	if (billingDetails.country != 'India') return
	const canonical = canonicalIndianState(billingDetails.state)
	if (canonical) billingDetails.state = canonical
}

const selectedChoiceKey = ref('')
const plutuMobile = ref('')
const requestedMethodName = ref('')
const requestedMethodNotes = ref('')
const unsupportedFeedback = ref('')
const lypayTransferRef = ref('')
const lypaySenderName = ref('')
const lypayFeedback = ref('')
const onepayInstitutionId = ref('')
const onepayCustomerIdentifier = ref('')

const onepayInstitutions = createResource({
	url: 'lms.lms.payments.get_onepay_institutions',
	auto: true,
})

const enabledGateways = createResource({
	url: 'payments.utils.get_enabled_payment_gateways',
	auto: true,
})

const lypayManual = createResource({
	url: 'lms.lms.payments.get_lypay_manual_details',
	auto: true,
})

const lypayManualSubmit = createResource({
	url: 'lms.lms.payments.submit_lypay_manual_payment',
})

const paymentChoices = computed(() => {
	const choices = []
	for (const gw of enabledGateways.data || []) {
		if (gw.name === 'Plutu') {
			choices.push(
				{ key: 'plutu:Local Bank Cards', gateway: 'Plutu', subGateway: 'Local Bank Cards', label: __('Local Bank Cards (Libya - LYD)'), isLibyanOnly: true, needsMobile: false },
				{ key: 'plutu:MPGS', gateway: 'Plutu', subGateway: 'MPGS', label: __('International Card / MPGS (USD / LYD)'), isLibyanOnly: false, needsMobile: false },
				{ key: 'plutu:Sadad', gateway: 'Plutu', subGateway: 'Sadad', label: __('Sadad Mobile OTP (Libya - LYD)'), isLibyanOnly: true, needsMobile: true },
				{ key: 'plutu:Adfali', gateway: 'Plutu', subGateway: 'Adfali', label: __('Adfali Mobile OTP (Libya - LYD)'), isLibyanOnly: true, needsMobile: true },
				{ key: 'plutu:T-Lync', gateway: 'Plutu', subGateway: 'T-Lync', label: __('T-Lync Wallet (Libya - LYD)'), isLibyanOnly: true, needsMobile: false }
			)
		} else {
			choices.push({
				key: `gw:${gw.name}`,
				gateway: gw.name,
				subGateway: null,
				label: gw.name === 'OnePay' ? __('OnePay Online (Libya - LYD)') : (gw.label || gw.name),
				isLibyanOnly: gw.name === 'OnePay' || gw.name === 'LyPay' || gw.name === 'Moamalat',
				needsMobile: false,
			})
		}
	}
	choices.push({
		key: 'lypay_manual',
		gateway: null,
		subGateway: null,
		label: __('LyPay IBAN Transfer (Free - LYD)'),
		isLibyanOnly: true,
		needsMobile: false,
	})
	choices.push({
		key: 'unsupported',
		gateway: null,
		subGateway: null,
		label: __('Other / Method Not Listed'),
		isLibyanOnly: false,
		needsMobile: false,
	})
	return choices
})

const selectedChoice = computed(() =>
	paymentChoices.value.find((c) => c.key === selectedChoiceKey.value)
)

watch(selectedChoiceKey, () => {
	unsupportedFeedback.value = ''
	lypayFeedback.value = ''
	if (selectedChoice.value?.needsMobile && !plutuMobile.value && billingDetails.phone) {
		plutuMobile.value = billingDetails.phone
	}
	if (orderSummary.data) {
		orderSummary.reload()
	}
})

const unsupportedRequest = createResource({
	url: 'lms.lms.payments.request_unsupported_payment_method',
})

const paymentLink = createResource({
	url: 'lms.lms.payments.get_payment_link',
	makeParams(values) {
		let data = {
			doctype: props.type == 'batch' ? 'LMS Batch' : 'LMS Course',
			docname: props.name,
			address: billingDetails,
			payment_for_certificate: props.type == 'certificate',
			coupon_code: appliedCoupon.value,
			country: selectedChoice.value?.isLibyanOnly ? 'Libya' : billingDetails.country,
			payment_gateway: selectedChoice.value?.gateway || undefined,
			plutu_sub_gateway: selectedChoice.value?.subGateway || undefined,
			mobile_no: plutuMobile.value || billingDetails.phone || undefined,
			customer_institution_id: onepayInstitutionId.value || undefined,
			customer_identifier: onepayCustomerIdentifier.value || billingDetails.phone || undefined,
		}
		return data
	},
})

const generatePaymentLink = () => {
	if (!isZeroAmount.value && selectedChoiceKey.value === 'lypay_manual') {
		if (!lypayTransferRef.value.trim()) {
			toast.error(__('Please enter your LyPay transfer reference.'))
			return
		}
		if (!billingDetails.member_consent) {
			showConsentWarning.value = true
			toast.error(__('Please provide your consent to proceed with the payment.'))
			return
		}
		const addrErr = validateAddress()
		if (addrErr) {
			toast.error(addrErr)
			return
		}
		lypayManualSubmit.submit(
			{
				doctype: props.type == 'batch' ? 'LMS Batch' : 'LMS Course',
				docname: props.name,
				address: billingDetails,
				payment_for_certificate: props.type == 'certificate' ? 1 : 0,
				transfer_reference: lypayTransferRef.value.trim(),
				sender_name: lypaySenderName.value.trim() || undefined,
				coupon_code: appliedCoupon.value || undefined,
			},
			{
				onSuccess(res) {
					if (res?.already_enrolled && res?.redirect_to) {
						window.location.href = res.redirect_to
						return
					}
					lypayFeedback.value = res?.message || __('LyPay transfer recorded.')
					toast.success(lypayFeedback.value)
				},
				onError(err) {
					showError(err)
				},
			}
		)
		return
	}
	if (!isZeroAmount.value && selectedChoiceKey.value === 'unsupported') {
		if (!requestedMethodName.value.trim()) {
			toast.error(__('Please enter your preferred payment method.'))
			return
		}
		unsupportedRequest.submit(
			{
				doctype: props.type == 'batch' ? 'LMS Batch' : 'LMS Course',
				docname: props.name,
				requested_method: requestedMethodName.value.trim(),
				currency: orderSummary.data?.currency,
				amount: orderSummary.data?.total_amount,
				notes: requestedMethodNotes.value.trim() || undefined,
			},
			{
				onSuccess(res) {
					unsupportedFeedback.value = res?.message || __('Request recorded.')
					toast.success(unsupportedFeedback.value)
				},
				onError(err) {
					showError(err)
				},
			}
		)
		return
	}
	paymentLink.submit(
		{},
		{
			validate() {
				if (!isZeroAmount.value && !selectedChoice.value?.gateway) {
					return __('Please choose a payment method.')
				}
				if (
					!isZeroAmount.value &&
					selectedChoice.value?.needsMobile &&
					!(plutuMobile.value || billingDetails.phone || '').trim()
				) {
					return __('Please enter your Libyan mobile number for OTP verification.')
				}
				if (
					!isZeroAmount.value &&
					selectedChoice.value?.gateway === 'OnePay' &&
					(!onepayInstitutionId.value || !(onepayCustomerIdentifier.value || billingDetails.phone || '').trim())
				) {
					return __('Please select your bank and enter your OnePay phone/customer ID.')
				}
				if (!billingDetails.source && fieldMeta.source?.reqd) {
					return __('Please let us know where you heard about us from.')
				}
				if (!billingDetails.member_consent) {
					showConsentWarning.value = true
					return __('Please provide your consent to proceed with the payment.')
				}
				return validateAddress()
			},
			onSuccess(data) {
				if (typeof data !== 'string' || !data) {
					toast.error(
						__('Could not start the payment. Please contact the administrator.')
					)
					return
				}
				capture('checkout_initiated', { type: props.type })
				window.location.href = data
			},
			onError(err) {
				showError(err)
			},
		}
	)
}

function applyCouponCode() {
	if (!appliedCoupon.value) {
		toast.error(__('Please enter a coupon code'))
		return
	}
	orderSummary.reload()
}

function removeCoupon() {
	appliedCoupon.value = null
	orderSummary.reload()
}

const validateAddress = () => {
	let billingFields = [
		'billing_name',
		'address_line1',
		'address_line2',
		'city',
		'state',
		'pincode',
		'country',
		'phone',
		'gstin',
		'pan',
	]
	let mandatoryFields = billingFields.filter((f) => fieldMeta[f]?.reqd)
	for (let field of mandatoryFields) {
		if (!billingDetails[field])
			return (
				'Please enter a valid ' +
				field
					.replaceAll('_', ' ')
					.toLowerCase()
					.replace(/\b\w/g, (s) => s.toUpperCase())
			)
	}

	if (billingDetails.gstin && !billingDetails.pan)
		return 'Please enter a valid pan number.'

	if (billingDetails.country != 'India') return

	if (!billingDetails.state) return __('Please select your state.')

	// The dropdown only ever yields canonical names; this catches an older
	// free-text address that no spelling of ours can resolve.
	const canonical = canonicalIndianState(billingDetails.state)
	if (!canonical) return __('Please select your state from the list.')
	billingDetails.state = canonical
}

// A validation failure arrives as an Error; handing that to toast.error renders
// an empty toast, which is why a rejected checkout looked like a dead button.
const showError = (err) => {
	toast.error(err.messages?.[0] || err.message || err)
}

const changeCurrency = (country) => {
	billingDetails.country = country
	normalizeState()
	orderSummary.reload()
}

const isZeroAmount = computed(() => {
	return orderSummary.data && parseFloat(orderSummary.data.total_amount) <= 0
})

watch(billingDetails, () => {
	if (billingDetails.member_consent) {
		showConsentWarning.value = false
	}
})

usePageMeta(() => {
	return {
		title: __('Billing Details'),
		icon: brand.favicon,
	}
})
</script>
