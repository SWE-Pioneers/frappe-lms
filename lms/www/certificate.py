from urllib.parse import quote

import frappe


def get_context(context):
	context.no_cache = 1
	template = frappe.db.get_value("LMS Certificate", frappe.form_dict.certificate_id, "template")
	certificate_id = frappe.form_dict.certificate_id
	template = quote(template)

	frappe.local.flags.redirect_location = f"/api/method/lms.lms.api.download_certificate_pdf?certificate={quote(str(certificate_id))}&template={template}"
	raise frappe.Redirect
