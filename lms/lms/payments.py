import frappe
from frappe import _
from frappe.desk.doctype.notification_log.notification_log import make_notification_logs
from frappe.utils import escape_html
from payments.utils import get_enabled_payment_gateways

LIBYAN_PLUTU_SUB_GATEWAYS = {"Sadad", "Adfali", "Local Bank Cards", "T-Lync"}

from lms.lms.utils import (
	complete_enrollment,
	get_lms_route,
	get_order_summary,
)

GATEWAY_NOT_CONFIGURED_TITLE = "Payment Gateway Not Configured"


def get_payment_gateway():
	return frappe.db.get_single_value("LMS Settings", "payment_gateway")


def validate_chosen_gateway(payment_gateway: str) -> None:
	enabled = {g["name"] for g in get_enabled_payment_gateways()}
	if payment_gateway not in enabled:
		frappe.throw(
			_("{0} is not an available payment method.").format(frappe.bold(payment_gateway)),
			title=_(GATEWAY_NOT_CONFIGURED_TITLE),
		)


def resolve_gateway(payment_gateway: str | None) -> str:
	"""A buyer's chosen gateway (validated against the enabled set) or, when none
	is chosen, the single configured default — today's behavior, unchanged."""
	if payment_gateway:
		validate_chosen_gateway(payment_gateway)
		return payment_gateway
	return get_payment_gateway()


def get_controller(payment_gateway):
	validate_payment_gateway(payment_gateway)

	from payments.utils import get_payment_gateway_controller

	return get_payment_gateway_controller(payment_gateway)


def validate_payment_gateway(payment_gateway):
	"""Fail with an actionable message instead of a permission error from the payments app."""
	if "payments" not in frappe.get_installed_apps():
		frappe.throw(
			_("The Payments app is not installed. Please contact the administrator."),
			title=_(GATEWAY_NOT_CONFIGURED_TITLE),
		)

	if not payment_gateway:
		frappe.throw(
			_("No payment gateway is configured. Please contact the administrator."),
			title=_(GATEWAY_NOT_CONFIGURED_TITLE),
		)

	if not frappe.db.exists("Payment Gateway", payment_gateway):
		frappe.throw(
			_("The configured payment gateway {0} does not exist. Please contact the administrator.").format(
				frappe.bold(payment_gateway)
			),
			title=_(GATEWAY_NOT_CONFIGURED_TITLE),
		)


@frappe.whitelist()
def get_payment_link(
	doctype: str,
	docname: str,
	address: dict,
	payment_for_certificate: int,
	coupon_code: str | None = None,
	country: str | None = None,
	payment_gateway: str | None = None,
	plutu_sub_gateway: str | None = None,
	mobile_no: str | None = None,
	customer_institution_id: str | None = None,
	customer_identifier: str | None = None,
):
	payment_gateway = resolve_gateway(payment_gateway)
	address = frappe._dict(address)
	redirect_to = get_redirect_url(doctype, docname, payment_for_certificate)

	summary_country = country
	if (payment_gateway == "Plutu" and plutu_sub_gateway in LIBYAN_PLUTU_SUB_GATEWAYS) or payment_gateway == "OnePay":
		summary_country = "Libya"

	details = frappe._dict(get_order_summary(doctype, docname, coupon=coupon_code, country=summary_country))
	title = details.title
	currency = details.currency
	original_amount = details.original_amount
	discount_amount = details.get("discount_amount", 0)
	gst_amount = details.get("gst_applied", 0)
	amount = original_amount - discount_amount
	amount_with_gst = get_amount_with_gst(amount, gst_amount)
	coupon = details.get("coupon")
	total_amount = amount_with_gst if amount_with_gst else amount

	# Checkout is reachable from a stale tab or the back button. Paying again for
	# access the learner already has would charge them twice, count another
	# coupon redemption, and grant nothing. The billing details they typed are
	# still worth keeping.
	if already_has_access(doctype, docname, payment_for_certificate):
		save_address(address)
		return redirect_to

	# Resolve the controller before writing anything: get_controller validates the
	# gateway and fails with an actionable message, so a misconfigured gateway
	# doesn't leave an orphan Address / LMS Payment row behind.
	controller = get_controller(payment_gateway) if total_amount > 0 else None

	payment = record_payment(
		address,
		doctype,
		docname,
		amount,
		original_amount,
		currency,
		amount_with_gst,
		discount_amount,
		payment_for_certificate,
		coupon_code,
		coupon,
	)

	if total_amount <= 0:
		frappe.db.set_value("LMS Payment", payment.name, "payment_received", 1)
		complete_enrollment(payment.name, doctype, docname)
		return redirect_to

	payment_details = {
		"amount": total_amount,
		"title": f"Payment for {doctype} {title} {docname}",
		"description": f"{address.billing_name}'s payment for {title}",
		"reference_doctype": doctype,
		"reference_docname": docname,
		"payer_email": frappe.session.user,
		"payer_name": address.billing_name,
		"currency": currency,
		"payment_gateway": payment_gateway,
		"redirect_to": redirect_to,
		"payment": payment.name,
	}
	if plutu_sub_gateway:
		payment_details["sub_gateway"] = plutu_sub_gateway
	effective_mobile = (mobile_no or address.get("phone") or "").strip()
	if effective_mobile:
		payment_details["mobile_no"] = effective_mobile
	if customer_institution_id:
		payment_details["customer_institution_id"] = customer_institution_id
	if customer_identifier or effective_mobile:
		payment_details["customer_identifier"] = customer_identifier or effective_mobile

	# The controller creates the order itself when no `order_id` is supplied
	# (see RazorpaySettings.get_payment_url). Pre-creating one here made the
	# gateway skip that branch and left two Integration Requests per attempt —
	# one in paise without an `order_id`, one in rupees with it — which
	# update_payment_record's "creation desc, limit 1" lookup can resolve to the
	# wrong row.
	return controller.get_payment_url(**payment_details)


def already_has_access(doctype: str, docname: str, payment_for_certificate: int) -> bool:
	member = frappe.session.user

	if int(payment_for_certificate):
		return bool(
			frappe.db.get_value(
				"LMS Enrollment", {"member": member, "course": docname}, "purchased_certificate"
			)
		)

	if doctype == "LMS Course":
		return bool(frappe.db.exists("LMS Enrollment", {"member": member, "course": docname}))

	return bool(frappe.db.exists("LMS Batch Enrollment", {"member": member, "batch": docname}))


def get_amount_with_gst(amount: float, gst_amount: float) -> float:
	amount_with_gst = 0
	if gst_amount:
		amount_with_gst = amount + gst_amount

	return amount_with_gst


def record_payment(
	address: dict,
	doctype: str,
	docname: str,
	amount: float,
	original_amount: float,
	currency: str,
	amount_with_gst: float = 0,
	discount_amount: float = 0,
	payment_for_certificate: int = 0,
	coupon_code: str | None = None,
	coupon: str | None = None,
):
	address = frappe._dict(address)
	address_name = save_address(address)

	payment_doc = frappe.new_doc("LMS Payment")
	payment_doc.update(
		{
			"member": frappe.session.user,
			"billing_name": address.billing_name,
			"address": address_name,
			"amount": amount,
			"currency": currency,
			"discount_amount": discount_amount,
			"amount_with_gst": amount_with_gst,
			"gstin": address.gstin,
			"pan": address.pan,
			"source": address.source,
			"payment_for_document_type": doctype,
			"payment_for_document": docname,
			"payment_for_certificate": payment_for_certificate,
			"member_consent": address.member_consent,
		}
	)
	if coupon_code:
		payment_doc.update(
			{
				"coupon": coupon,
				"coupon_code": coupon_code,
				"discount_amount": discount_amount,
				"original_amount": original_amount,
			}
		)

	payment_doc.save(ignore_permissions=True)
	return payment_doc


def get_redirect_url(doctype: str, docname: str, payment_for_certificate: int) -> str:
	if int(payment_for_certificate):
		return get_lms_route(f"courses/{docname}/certification")
	elif doctype == "LMS Course":
		return get_lms_route(f"courses/{docname}")
	else:
		return get_lms_route(f"batches/{docname}")


def save_address(address: dict) -> str:
	filters = {"email_id": frappe.session.user}
	exists = frappe.db.exists("Address", filters)
	if exists:
		address_doc = frappe.get_last_doc("Address", filters=filters)
	else:
		address_doc = frappe.new_doc("Address")

	address_doc.update(address)
	address_doc.update(
		{
			"address_title": frappe.db.get_value("User", frappe.session.user, "full_name"),
			"address_type": "Billing",
			"is_primary_address": 1,
			"email_id": frappe.session.user,
		}
	)
	address_doc.save(ignore_permissions=True)
	return address_doc.name


@frappe.whitelist()
def request_unsupported_payment_method(
	doctype: str,
	docname: str,
	requested_method: str,
	currency: str | None = None,
	amount: float | int | None = None,
	notes: str | None = None,
):
	"""Record a learner's request for an unsupported payment method and notify admins."""
	if frappe.session.user == "Guest":
		frappe.throw(_("Please login to submit a payment method request."), frappe.PermissionError)

	if doctype not in ("LMS Course", "LMS Batch") or not frappe.db.exists(doctype, docname):
		frappe.throw(_("Invalid item specified."), frappe.DoesNotExistError)

	method_clean = str(requested_method or "").strip()[:140]
	if not method_clean:
		frappe.throw(_("Please specify the payment method you would like to use."))

	notes_clean = str(notes or "").strip()[:500]
	item_title = frappe.db.get_value(doctype, docname, "title") or docname
	requester = frappe.session.user

	comment_html = (
		f"<p><strong>Unsupported Payment Method Request</strong></p>"
		f"<p>User: {escape_html(requester)}<br>"
		f"Method: {escape_html(method_clean)}<br>"
		f"Amount: {escape_html(str(amount or ''))} {escape_html(str(currency or ''))}"
	)
	if notes_clean:
		comment_html += f"<br>Notes: {escape_html(notes_clean)}"
	comment_html += "</p>"

	frappe.get_doc(
		{
			"doctype": "Comment",
			"comment_type": "Comment",
			"reference_doctype": doctype,
			"reference_name": docname,
			"comment_email": requester,
			"content": comment_html,
		}
	).insert(ignore_permissions=True)

	admin_users = frappe.get_all(
		"Has Role",
		filters={"role": ["in", ["Moderator", "System Manager"]], "parenttype": "User"},
		pluck="parent",
	)
	recipients = sorted(
		{u for u in admin_users if u not in ("Guest",) and frappe.db.get_value("User", u, "enabled")}
	)
	subject = _("Payment method request: {0} ({1})").format(method_clean, item_title)
	if recipients:
		make_notification_logs(
			{
				"subject": subject,
				"email_content": comment_html,
				"document_type": doctype,
				"document_name": docname,
				"from_user": requester,
				"type": "Alert",
			},
			recipients,
		)
		if frappe.db.exists("Email Account", {"enable_outgoing": 1}):
			try:
				frappe.sendmail(
					recipients=recipients,
					subject=subject,
					message=comment_html,
					now=True,
				)
			except Exception:
				frappe.log_error(frappe.get_traceback(), "Unsupported Payment Request Email Error")

	return {
		"recorded": True,
		"requested_method": method_clean,
		"message": _(
			"We recorded your request to pay with {0}. Our team has been notified and will contact you shortly."
		).format(method_clean),
	}


def _notify_admins(
	subject: str, html_body: str, doctype: str, docname: str, requester: str, error_title: str
) -> None:
	admin_users = frappe.get_all(
		"Has Role",
		filters={"role": ["in", ["Moderator", "System Manager"]], "parenttype": "User"},
		pluck="parent",
	)
	recipients = sorted(
		{u for u in admin_users if u not in ("Guest",) and frappe.db.get_value("User", u, "enabled")}
	)
	if not recipients:
		return
	make_notification_logs(
		{
			"subject": subject,
			"email_content": html_body,
			"document_type": doctype,
			"document_name": docname,
			"from_user": requester,
			"type": "Alert",
		},
		recipients,
	)
	if frappe.db.exists("Email Account", {"enable_outgoing": 1}):
		try:
			frappe.sendmail(
				recipients=recipients,
				subject=subject,
				message=html_body,
				now=True,
			)
		except Exception:
			frappe.log_error(frappe.get_traceback(), error_title)


@frappe.whitelist()
def get_lypay_manual_details():
	"""Return configured LyPay IBAN and account holder details for manual zero-fee transfers."""
	if not frappe.db.exists("DocType", "LyPay Settings"):
		return {"configured": False, "iban": "", "account_name": ""}
	settings = frappe.get_single("LyPay Settings")
	iban = (settings.get("lypay_creditor_iban") or "").strip()
	account_name = (settings.get("lypay_creditor_name") or "").strip()
	return {
		"configured": bool(iban),
		"iban": iban,
		"account_name": account_name,
	}


@frappe.whitelist()
def submit_lypay_manual_payment(
	doctype: str,
	docname: str,
	address: dict | str,
	payment_for_certificate: int = 0,
	transfer_reference: str = "",
	sender_name: str | None = None,
	coupon_code: str | None = None,
	notes: str | None = None,
):
	"""Record a zero-fee manual LyPay IBAN transfer awaiting admin confirmation."""
	if frappe.session.user == "Guest":
		frappe.throw(_("Please login to submit a payment."), frappe.PermissionError)

	if doctype not in ("LMS Course", "LMS Batch") or not frappe.db.exists(doctype, docname):
		frappe.throw(_("Invalid item specified."), frappe.DoesNotExistError)

	ref_clean = str(transfer_reference or "").strip()[:140]
	if not ref_clean:
		frappe.throw(_("Please enter your LyPay transfer reference."))

	if isinstance(address, str):
		address = frappe.parse_json(address)
	address = frappe._dict(address or {})

	redirect_to = get_redirect_url(doctype, docname, payment_for_certificate)
	if already_has_access(doctype, docname, payment_for_certificate):
		save_address(address)
		return {"already_enrolled": True, "redirect_to": redirect_to}

	details = frappe._dict(get_order_summary(doctype, docname, coupon=coupon_code, country="Libya"))
	amount = details.original_amount - details.get("discount_amount", 0)
	gst_amount = details.get("gst_applied", 0)
	amount_with_gst = get_amount_with_gst(amount, gst_amount)
	total_amount = amount_with_gst if amount_with_gst else amount

	payment = record_payment(
		address,
		doctype,
		docname,
		amount,
		details.original_amount,
		details.currency,
		amount_with_gst,
		details.get("discount_amount", 0),
		payment_for_certificate,
		coupon_code,
		details.get("coupon"),
	)

	if total_amount <= 0:
		frappe.db.set_value("LMS Payment", payment.name, "payment_received", 1)
		complete_enrollment(payment.name, doctype, docname)
		return {"already_enrolled": True, "redirect_to": redirect_to, "payment": payment.name}

	lypay = get_lypay_manual_details()
	sender_clean = str(sender_name or address.get("billing_name") or "").strip()[:140]
	notes_clean = str(notes or "").strip()[:500]
	item_title = details.title or docname
	requester = frappe.session.user

	comment_html = (
		f"<p><strong>Manual LyPay IBAN Transfer (Pending Confirmation)</strong></p>"
		f"<p>Payment Record: {escape_html(payment.name)}<br>"
		f"Student: {escape_html(requester)}<br>"
		f"Amount: {escape_html(str(total_amount))} {escape_html(str(details.currency))}<br>"
		f"Transfer Reference: {escape_html(ref_clean)}<br>"
		f"Sender Name: {escape_html(sender_clean)}"
	)
	if lypay.get("iban"):
		comment_html += f"<br>Destination IBAN: {escape_html(lypay['iban'])}"
	if notes_clean:
		comment_html += f"<br>Notes: {escape_html(notes_clean)}"
	comment_html += "</p>"

	frappe.get_doc(
		{
			"doctype": "Comment",
			"comment_type": "Comment",
			"reference_doctype": "LMS Payment",
			"reference_name": payment.name,
			"comment_email": requester,
			"content": comment_html,
		}
	).insert(ignore_permissions=True)

	subject = _("LyPay transfer awaiting confirmation: {0} ({1})").format(payment.name, item_title)
	_notify_admins(
		subject, comment_html, "LMS Payment", payment.name, requester, "LyPay Manual Notification Error"
	)

	return {
		"payment": payment.name,
		"status": "Pending Confirmation",
		"amount": total_amount,
		"currency": details.currency,
		"transfer_reference": ref_clean,
		"message": _(
			"Your LyPay transfer ({0}) has been recorded under payment {1}. Access will unlock once confirmed."
		).format(ref_clean, payment.name),
	}


@frappe.whitelist()
def confirm_manual_lypay_payment(payment_name: str):
	"""Confirm a pending manual LyPay payment and enroll the learner."""
	frappe.only_for(["Moderator", "System Manager"])
	payment = frappe.get_doc("LMS Payment", payment_name)
	if not payment.payment_received:
		frappe.db.set_value("LMS Payment", payment.name, "payment_received", 1)
	prev_user = frappe.session.user
	try:
		frappe.set_user(payment.member)
		complete_enrollment(payment.name, payment.payment_for_document_type, payment.payment_for_document)
	finally:
		frappe.set_user(prev_user)
	return {
		"confirmed": True,
		"payment": payment.name,
		"member": payment.member,
		"document_type": payment.payment_for_document_type,
		"document": payment.payment_for_document,
	}


@frappe.whitelist()
def get_onepay_institutions():
	"""Return OnePay customer institutions if OnePay is enabled and configured."""
	from payments.utils import is_gateway_configured

	if not frappe.db.get_value("Payment Gateway", "OnePay", "show_in_checkout"):
		return []
	if not is_gateway_configured("OnePay"):
		return []
	return frappe.get_single("OnePay Settings").get_institutions()
