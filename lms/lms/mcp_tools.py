# Copyright (c) 2026, SWE Pioneers and contributors
# For license information, please see license.txt

"""LMS-native helper endpoints expanding Frappe built-in MCP (/api/v2/mcp).

Each @frappe.whitelist() method here is callable through `/api/v2/mcp` via
`call_method` and handles multi-record LMS invariants atomically so AI agents
never leave orphaned Chapter Reference / Lesson Reference rows, missing File
records, or half-populated quizzes, programs, badges, coupons, or CSV imports.
"""

from __future__ import annotations

import base64
import binascii
import csv
import io
import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import urllib.error
import urllib.request
from urllib.parse import quote, urlparse

import frappe
from frappe import _
from frappe.utils import cint, flt, nowdate, validate_email_address

from lms.lms.api import (
	add_lesson,
	save_certificate_details,
	validate_meta_data_permissions,
	validate_meta_tags,
)
from lms.lms.doctype.lms_badge.lms_badge import award as award_badge_doc, eval_condition
from lms.lms.doctype.lms_certificate.lms_certificate import get_default_certificate_template
from lms.lms.utils import (
	can_modify_batch,
	can_modify_course,
	create_user,
	generate_slug,
	get_editorjs_blocks,
	sanitize_editorjs,
	validate_image,
)

STAFF_ROLES = ["Moderator", "Course Creator", "Batch Evaluator", "System Manager"]
ADMIN_ROLES = ["Moderator", "System Manager"]

ALLOWED_MEDIA_EXTENSIONS = {
	".png",
	".jpg",
	".jpeg",
	".webp",
	".gif",
	".pdf",
	".csv",
	".xlsx",
	".xls",
	".docx",
	".pptx",
	".zip",
	".mp4",
	".mp3",
}
MAX_MEDIA_BYTES = 10 * 1024 * 1024
MAX_CSV_ROWS = 500

ALLOWED_MEDIA_TARGET_FIELDS = {
	("LMS Course", "image"),
	("LMS Batch", "meta_image"),
	("LMS Badge", "image"),
	("LMS Settings", "meta_image"),
	("Website Settings", "app_logo"),
	("Website Settings", "favicon"),
	("Website Settings", "footer_logo"),
	("User", "user_image"),
}

ALLOWED_LMS_SETTINGS_FIELDS = {
	"allow_guest_access",
	"disable_signup",
	"custom_signup_content",
	"courses",
	"batches",
	"certified_members",
	"certifications",
	"programming_exercises",
	"jobs",
	"allow_job_posting",
	"statistics",
	"notifications",
	"show_dashboard",
	"show_courses",
	"show_students",
	"show_assessments",
	"show_live_class",
	"show_discussions",
	"show_emails",
	"enforce_video_completion",
	"enforce_quiz_completion",
	"enforce_assignment_completion",
	"lesson_dwell_time",
	"payment_gateway",
	"default_currency",
	"meta_description",
	"meta_image",
	"meta_keywords",
	"contact_us_email",
	"contact_us_url",
}

ALLOWED_WEBSITE_SETTINGS_FIELDS = {
	"app_name",
	"app_logo",
	"favicon",
	"footer_logo",
	"title_prefix",
	"copyright",
	"address",
	"home_page",
	"disable_signup",
}

ALLOWED_SYSTEM_SETTINGS_FIELDS = {
	"language",
	"country",
	"time_zone",
	"currency",
	"date_format",
	"server_name",
	"agent_instructions",
	"setup_complete",
}

COURSE_CSV_HEADER_MAP = {
	"id": "name",
	"name": "name",
	"هوية شخصية": "name",
	"title": "title",
	"اللقب": "title",
	"category": "category",
	"فئة": "category",
	"tags": "tags",
	"بطاقات": "tags",
	"status": "status",
	"الحالة": "status",
	"image": "image",
	"معاينة الصورة": "image",
	"card_gradient": "card_gradient",
	"اللون": "card_gradient",
	"video_link": "video_link",
	"رابط تضمين الفيديو": "video_link",
	"published": "published",
	"نشرت": "published",
	"published_on": "published_on",
	"نشرت في": "published_on",
	"upcoming": "upcoming",
	"القادمة": "upcoming",
	"featured": "featured",
	"متميز": "featured",
	"disable_self_learning": "disable_self_learning",
	"تعطيل التعلم الذاتي": "disable_self_learning",
	"short_introduction": "short_introduction",
	"مقدمة قصيرة": "short_introduction",
	"description": "description",
	"وصف": "description",
	"paid_course": "paid_course",
	"دورة تدريبية مدفوعة": "paid_course",
	"paid_certificate": "paid_certificate",
	"شهادة مدفوعة": "paid_certificate",
	"enable_certification": "enable_certification",
	"شهادة الإتمام": "enable_certification",
	"course_price": "course_price",
	"كمية": "course_price",
	"currency": "currency",
	"العملة": "currency",
	"evaluator": "evaluator",
	"المقيّم": "evaluator",
	"timezone": "timezone",
	"المنطقة الزمنية": "timezone",
	"instructor": "instructor",
	"instructors": "instructors",
	"مدرّب (المدرّبون)": "instructor",
	"chapters": "chapters",
}

BATCH_CSV_HEADER_MAP = {
	"id": "name",
	"name": "name",
	"هوية شخصية": "name",
	"published": "published",
	"نشرت": "published",
	"title": "title",
	"اللقب": "title",
	"start_date": "start_date",
	"تاريخ البدء": "start_date",
	"end_date": "end_date",
	"نهاية التاريخ": "end_date",
	"allow_self_enrollment": "allow_self_enrollment",
	"السماح بالتسجيل الذاتي": "allow_self_enrollment",
	"start_time": "start_time",
	"بداية الوقت": "start_time",
	"end_time": "end_time",
	"وقت الانتهاء": "end_time",
	"timezone": "timezone",
	"المنطقة الزمنية": "timezone",
	"seat_count": "seat_count",
	"عدد المقاعد": "seat_count",
	"category": "category",
	"فئة": "category",
	"evaluation": "evaluation",
	"تقييم": "evaluation",
	"evaluation_end_date": "evaluation_end_date",
	"تاريخ انتهاء التقييم": "evaluation_end_date",
	"certification": "certification",
	"الشهادة": "certification",
	"description": "description",
	"وصف": "description",
	"batch_details": "batch_details",
	"تفاصيل الدفعة": "batch_details",
	"medium": "medium",
	"متوسط": "medium",
	"conferencing_provider": "conferencing_provider",
	"مزود الاجتماعات المرئية": "conferencing_provider",
	"video_link": "video_link",
	"فيديو المعاينة": "video_link",
	"meta_image": "meta_image",
	"صورة ميتا": "meta_image",
	"show_live_class": "show_live_class",
	"عرض الصف المباشر": "show_live_class",
	"allow_future": "allow_future",
	"السماح بالوصول إلى التواريخ المستقبلية": "allow_future",
	"paid_batch": "paid_batch",
	"دفعة مدفوعة": "paid_batch",
	"amount": "amount",
	"كمية": "amount",
	"currency": "currency",
	"العملة": "currency",
	"instructor": "instructor",
	"instructors": "instructors",
	"مدرّب (المدرّبون)": "instructor",
	"course": "courses",
	"courses": "courses",
	"المقرر التعليمي (الدورات التدريبية)": "courses",
}

STUDENT_CSV_HEADER_MAP = {
	"email": "email",
	"البريد الإلكتروني": "email",
	"first_name": "first_name",
	"الاسم الأول": "first_name",
	"last_name": "last_name",
	"الاسم الأخير": "last_name",
	"full_name": "full_name",
	"الاسم الكامل": "full_name",
	"language": "language",
	"اللغة": "language",
	"phone": "phone",
	"mobile_no": "phone",
	"الهاتف": "phone",
	"courses": "courses",
	"course": "courses",
	"الدورات": "courses",
	"batches": "batches",
	"batch": "batches",
	"الدفعات": "batches",
	"programs": "programs",
	"program": "programs",
	"البرامج": "programs",
}


def _require_roles(roles: list[str] | tuple[str, ...]) -> None:
	frappe.only_for(list(roles))


def _parse_json_arg(value, field_name: str, expected_type=None):
	if value is None:
		return None
	if isinstance(value, str):
		text = value.strip()
		if not text:
			return None
		try:
			value = json.loads(text)
		except ValueError as exc:
			frappe.throw(_("Invalid JSON for {0}: {1}").format(field_name, exc))
	if expected_type and not isinstance(value, expected_type):
		frappe.throw(_("{0} must be of type {1}.").format(field_name, expected_type.__name__))
	return value


def _parse_list_or_json(value, field_name: str) -> list | None:
	if value is None:
		return None
	if isinstance(value, list):
		return value
	if isinstance(value, str):
		text = value.strip()
		if not text:
			return None
		if text.startswith("["):
			return _parse_json_arg(text, field_name, list)
		if text.startswith("{"):
			return [_parse_json_arg(text, field_name, dict)]
		return _split_list_value(text)
	frappe.throw(_("{0} must be a list or delimited string.").format(field_name))


def _save_with_optional_name(doc, custom_name: str | None = None) -> None:
	if doc.is_new() and custom_name:
		doc.insert(ignore_permissions=True, set_name=custom_name)
	else:
		doc.save(ignore_permissions=True)


def _as_bool(value, default: int = 0) -> int:
	if value is None or value == "":
		return default
	if isinstance(value, bool):
		return int(value)
	if isinstance(value, int | float):
		return 1 if value else 0
	text = str(value).strip().lower()
	if text in {"1", "true", "yes", "y", "نعم"}:
		return 1
	if text in {"0", "false", "no", "n", "لا"}:
		return 0
	return default


def _split_list_value(value) -> list[str]:
	if value is None:
		return []
	if isinstance(value, list):
		return [str(v).strip() for v in value if str(v).strip()]
	text = str(value).strip()
	if not text:
		return []
	if text.startswith("["):
		parsed = _parse_json_arg(text, "list", list)
		return [str(v).strip() for v in (parsed or []) if str(v).strip()]
	return [part.strip() for part in re.split(r"[;|,]", text) if part.strip()]


def _ensure_category(category: str | None) -> str | None:
	if not category:
		return None
	category = str(category).strip()
	if not category:
		return None
	if not frappe.db.exists("LMS Category", category):
		doc = frappe.new_doc("LMS Category")
		doc.category = category
		doc.insert(ignore_permissions=True)
	return category


def _ensure_instructor_exists(email: str) -> str:
	email = str(email).strip()
	if not frappe.db.exists("User", email):
		frappe.throw(_("Instructor user {0} does not exist.").format(email), frappe.DoesNotExistError)
	return email


def _ensure_course_evaluator(email: str) -> str:
	email = _ensure_instructor_exists(email)
	if not frappe.db.exists("Course Evaluator", email):
		doc = frappe.new_doc("Course Evaluator")
		doc.evaluator = email
		doc.insert(ignore_permissions=True)
	return email


def _require_course_access(course_name: str | None) -> None:
	if course_name:
		if not frappe.db.exists("LMS Course", course_name):
			frappe.throw(_("Course {0} does not exist.").format(course_name), frappe.DoesNotExistError)
		if not can_modify_course(course_name):
			frappe.throw(_("You do not have permission to modify this course."), frappe.PermissionError)
	else:
		_require_roles(["Moderator", "Course Creator", "System Manager"])


def _require_batch_access(batch_name: str | None) -> None:
	if batch_name:
		if not frappe.db.exists("LMS Batch", batch_name):
			frappe.throw(_("Batch {0} does not exist.").format(batch_name), frappe.DoesNotExistError)
		if not can_modify_batch(batch_name):
			frappe.throw(_("You do not have permission to modify this batch."), frappe.PermissionError)
	else:
		_require_roles(["Moderator", "Batch Evaluator", "Course Creator", "System Manager"])


def _build_editorjs_content(
	content: str | None = None,
	blocks: list[dict] | None = None,
	quiz: str | None = None,
	assignment: str | None = None,
) -> str | None:
	if content is not None and isinstance(content, str) and content.strip():
		stripped = content.strip()
		try:
			parsed = json.loads(stripped)
			if isinstance(parsed, dict) and isinstance(parsed.get("blocks"), list):
				doc_blocks = list(parsed["blocks"])
				payload = parsed
			else:
				doc_blocks = [
					{"id": frappe.generate_hash(length=8), "type": "paragraph", "data": {"text": stripped}}
				]
				payload = {"time": 1770000000000, "blocks": doc_blocks, "version": "2.29.0"}
		except ValueError:
			doc_blocks = [
				{"id": frappe.generate_hash(length=8), "type": "paragraph", "data": {"text": stripped}}
			]
			payload = {"time": 1770000000000, "blocks": doc_blocks, "version": "2.29.0"}
	elif blocks is not None:
		doc_blocks = list(blocks)
		payload = {"time": 1770000000000, "blocks": doc_blocks, "version": "2.29.0"}
	else:
		if not quiz and not assignment:
			return None
		doc_blocks = []
		payload = {"time": 1770000000000, "blocks": doc_blocks, "version": "2.29.0"}

	if quiz and not any(
		b.get("type") == "quiz" and (b.get("data") or {}).get("quiz") == quiz for b in doc_blocks
	):
		doc_blocks.append({"id": frappe.generate_hash(length=8), "type": "quiz", "data": {"quiz": quiz}})
	if assignment and not any(
		b.get("type") == "assignment" and (b.get("data") or {}).get("assignment") == assignment
		for b in doc_blocks
	):
		doc_blocks.append(
			{"id": frappe.generate_hash(length=8), "type": "assignment", "data": {"assignment": assignment}}
		)

	for b in doc_blocks:
		if b.get("type") == "list" and isinstance((b.get("data") or {}).get("items"), list):
			b["data"]["items"] = [
				{"content": item, "items": []} if isinstance(item, str) else item
				for item in b["data"]["items"]
			]

	return sanitize_editorjs(json.dumps(payload, ensure_ascii=False))


def _ensure_chapter_linked(course_name: str, chapter_name: str) -> None:
	if frappe.db.exists(
		"Chapter Reference",
		{
			"parent": course_name,
			"parenttype": "LMS Course",
			"parentfield": "chapters",
			"chapter": chapter_name,
		},
	):
		return
	course_doc = frappe.get_doc("LMS Course", course_name)
	course_doc.append("chapters", {"chapter": chapter_name})
	course_doc.save(ignore_permissions=True)


def _ensure_lesson_linked(chapter_name: str, lesson_name: str) -> None:
	if frappe.db.exists(
		"Lesson Reference",
		{
			"parent": chapter_name,
			"parenttype": "Course Chapter",
			"parentfield": "lessons",
			"lesson": lesson_name,
		},
	):
		return
	chapter_doc = frappe.get_doc("Course Chapter", chapter_name)
	chapter_doc.append("lessons", {"lesson": lesson_name})
	chapter_doc.save(ignore_permissions=True)


def _validate_safe_https_url(url: str) -> str:
	parsed = urlparse(url.strip())
	if parsed.scheme != "https" or not parsed.hostname:
		frappe.throw(_("Only HTTPS URLs with a valid hostname are permitted."))

	host = parsed.hostname.lower()
	if host in {"localhost", "127.0.0.1", "::1"} or host.endswith(".local"):
		frappe.throw(_("Private or local network URLs are not permitted."))

	try:
		infos = socket.getaddrinfo(host, parsed.port or 443, type=socket.SOCK_STREAM)
	except socket.gaierror as exc:
		frappe.throw(_("Could not resolve host {0}: {1}").format(host, exc))

	for info in infos:
		ip_str = info[4][0].split("%")[0]
		ip_obj = ipaddress.ip_address(ip_str)
		if (
			ip_obj.is_private
			or ip_obj.is_loopback
			or ip_obj.is_link_local
			or ip_obj.is_multicast
			or ip_obj.is_reserved
			or ip_obj.is_unspecified
		):
			frappe.throw(_("URL resolves to a disallowed private/internal IP address."))

	return url.strip()


def _validate_external_link(url: str) -> str:
	text = str(url).strip()
	parsed = urlparse(text)
	if parsed.scheme not in {"https", "http"} or not parsed.hostname:
		frappe.throw(_("Invalid external URL: {0}. Expected an http(s) URL.").format(text))
	host = parsed.hostname.lower()
	if host in {"localhost", "127.0.0.1", "::1"} or host.endswith(".local"):
		frappe.throw(_("Private or local network URLs are not permitted."))
	try:
		ip_obj = ipaddress.ip_address(host)
		if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_reserved:
			frappe.throw(_("Private or internal IP URLs are not permitted."))
	except ValueError:
		pass
	return text


def _validate_file_ref(path: str | None) -> str | None:
	if not path:
		return path
	text = str(path).strip()
	if not text:
		return None
	if text.startswith(("/files/", "/private/files/")):
		return text
	if text.startswith("https://"):
		return _validate_safe_https_url(text)
	frappe.throw(
		_("Invalid file/image path: {0}. Upload via upload_lms_media or provide an HTTPS URL.").format(text)
	)


@frappe.whitelist(methods=["GET", "POST"])
def get_lms_admin_overview() -> dict:
	"""Return a compact LMS inventory, settings state, and broken-link integrity audit."""
	_require_roles(STAFF_ROLES)

	courses = frappe.get_all(
		"LMS Course",
		fields=["name", "title", "published", "paid_course", "course_price", "currency", "image", "category"],
		order_by="modified desc",
	)
	broken_chapter_refs = [
		{"course": ref.parent, "missing_chapter": ref.chapter}
		for ref in frappe.get_all("Chapter Reference", fields=["parent", "chapter"])
		if not frappe.db.exists("Course Chapter", ref.chapter)
	]
	broken_lesson_refs = [
		{"chapter": ref.parent, "missing_lesson": ref.lesson}
		for ref in frappe.get_all("Lesson Reference", fields=["parent", "lesson"])
		if not frappe.db.exists("Course Lesson", ref.lesson)
	]
	orphan_chapters = [
		ch.name
		for ch in frappe.get_all("Course Chapter", fields=["name"])
		if not frappe.db.exists("Chapter Reference", {"chapter": ch.name})
	]
	orphan_lessons = [
		ls.name
		for ls in frappe.get_all("Course Lesson", fields=["name"])
		if not frappe.db.exists("Lesson Reference", {"lesson": ls.name})
	]

	lms_settings = frappe.get_single("LMS Settings")
	website_settings = frappe.get_single("Website Settings")
	system_settings = frappe.get_single("System Settings")

	return {
		"counts": {
			"courses": len(courses),
			"chapters": frappe.db.count("Course Chapter"),
			"lessons": frappe.db.count("Course Lesson"),
			"batches": frappe.db.count("LMS Batch"),
			"programs": frappe.db.count("LMS Program"),
			"quizzes": frappe.db.count("LMS Quiz"),
			"questions": frappe.db.count("LMS Question"),
			"assignments": frappe.db.count("LMS Assignment"),
			"badges": frappe.db.count("LMS Badge"),
			"coupons": frappe.db.count("LMS Coupon"),
			"enrollments": frappe.db.count("LMS Enrollment"),
			"batch_enrollments": frappe.db.count("LMS Batch Enrollment"),
			"certificates": frappe.db.count("LMS Certificate"),
			"live_classes": frappe.db.count("LMS Live Class"),
			"programming_exercises": frappe.db.count("LMS Programming Exercise"),
		},
		"courses": courses,
		"integrity": {
			"broken_chapter_refs": broken_chapter_refs,
			"broken_lesson_refs": broken_lesson_refs,
			"orphan_chapters": orphan_chapters,
			"orphan_lessons": orphan_lessons,
		},
		"enabled_currencies": frappe.get_all("Currency", filters={"enabled": 1}, pluck="name"),
		"payment_gateways": frappe.get_all("Payment Gateway", fields=["name", "show_in_checkout"]),
		"settings": {
			"lms": {
				"allow_guest_access": lms_settings.allow_guest_access,
				"disable_signup": lms_settings.disable_signup,
				"payment_gateway": lms_settings.payment_gateway,
				"default_currency": lms_settings.default_currency,
				"contact_us_email": lms_settings.contact_us_email,
				"meta_description": lms_settings.meta_description,
				"meta_image": lms_settings.meta_image,
			},
			"website": {
				"app_name": website_settings.app_name,
				"app_logo": website_settings.app_logo,
				"favicon": website_settings.favicon,
				"home_page": website_settings.home_page,
			},
			"system": {
				"language": system_settings.language,
				"country": system_settings.country,
				"time_zone": system_settings.time_zone,
				"currency": system_settings.currency,
				"enable_mcp": system_settings.enable_mcp,
			},
		},
	}


@frappe.whitelist()
def get_course_curriculum(course: str) -> dict:
	"""Return full chapter and lesson IDs, titles, quizzes, and embedded assignments for a course."""
	_require_course_access(course)
	course_doc = frappe.get_doc("LMS Course", course)
	chapters = []
	for ch_ref in sorted(course_doc.chapters or [], key=lambda r: r.idx or 0):
		ch_doc = frappe.get_doc("Course Chapter", ch_ref.chapter)
		lessons = []
		for ls_ref in sorted(ch_doc.lessons or [], key=lambda r: r.idx or 0):
			ls_row = frappe.db.get_value(
				"Course Lesson",
				ls_ref.lesson,
				["name", "title", "quiz_id", "include_in_preview", "content"],
				as_dict=True,
			)
			if not ls_row:
				continue
			assignments = []
			block_quizzes = []
			for block in get_editorjs_blocks(ls_row.content):
				b_type = block.get("type")
				b_data = block.get("data") or {}
				if b_type == "assignment" and b_data.get("assignment"):
					assignments.append(b_data.get("assignment"))
				elif b_type == "quiz" and b_data.get("quiz"):
					block_quizzes.append(b_data.get("quiz"))
			lessons.append(
				{
					"idx": ls_ref.idx,
					"lesson": ls_row.name,
					"title": ls_row.title,
					"quiz_id": ls_row.quiz_id,
					"block_quizzes": block_quizzes,
					"assignments": assignments,
					"include_in_preview": ls_row.include_in_preview,
				}
			)
		chapters.append(
			{
				"idx": ch_ref.idx,
				"chapter": ch_doc.name,
				"title": ch_doc.title,
				"lessons": lessons,
			}
		)
	return {
		"course": course_doc.name,
		"title": course_doc.title,
		"published": course_doc.published,
		"paid_course": course_doc.paid_course,
		"course_price": course_doc.course_price,
		"currency": course_doc.currency,
		"chapters": chapters,
	}


@frappe.whitelist()
def upload_lms_media(
	filename: str,
	content_base64: str | None = None,
	source_url: str | None = None,
	is_private: int | bool = 0,
	attached_to_doctype: str | None = None,
	attached_to_name: str | None = None,
	attached_to_field: str | None = None,
	set_on_field: int | bool = 0,
) -> dict:
	"""Upload a safe media/document file via base64 or HTTPS URL and return its File doc & URL."""
	_require_roles(STAFF_ROLES)

	clean_name = os.path.basename(str(filename or "").strip())
	clean_name = re.sub(r"[^A-Za-z0-9._\-\u0600-\u06FF]", "_", clean_name)
	if not clean_name or clean_name.startswith("."):
		frappe.throw(_("A valid filename with extension is required."))

	ext = os.path.splitext(clean_name)[1].lower()
	if ext not in ALLOWED_MEDIA_EXTENSIONS:
		frappe.throw(_("File extension '{0}' is not permitted for LMS media uploads.").format(ext))

	if bool(content_base64) == bool(source_url):
		frappe.throw(_("Provide exactly one of content_base64 or source_url."))

	if attached_to_doctype and attached_to_name:
		if not frappe.has_permission(attached_to_doctype, "write", attached_to_name):
			frappe.throw(
				_("You do not have write permission on {0} {1}.").format(
					attached_to_doctype, attached_to_name
				),
				frappe.PermissionError,
			)

	if content_base64:
		payload_b64 = str(content_base64).strip()
		if payload_b64.startswith("data:") and "," in payload_b64:
			payload_b64 = payload_b64.split(",", 1)[1]
		try:
			raw_bytes = base64.b64decode(payload_b64, validate=True)
		except (binascii.Error, ValueError):
			frappe.throw(_("Invalid base64 content."))
		if len(raw_bytes) > MAX_MEDIA_BYTES:
			frappe.throw(_("Uploaded file exceeds the 10 MB limit."))
	else:
		safe_url = _validate_safe_https_url(str(source_url))
		req = urllib.request.Request(safe_url, headers={"User-Agent": "Frappe-LMS-MCP/1.0"})
		try:
			with urllib.request.urlopen(req, timeout=15) as resp:
				raw_bytes = resp.read(MAX_MEDIA_BYTES + 1)
		except (urllib.error.URLError, TimeoutError) as exc:
			frappe.throw(_("Could not fetch media URL: {0}").format(exc))
		if len(raw_bytes) > MAX_MEDIA_BYTES:
			frappe.throw(_("Remote file exceeds the 10 MB limit."))

	if not raw_bytes:
		frappe.throw(_("Uploaded file content cannot be empty."))

	file_doc = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": clean_name,
			"is_private": _as_bool(is_private, 0),
			"content": raw_bytes,
			"attached_to_doctype": attached_to_doctype,
			"attached_to_name": attached_to_name,
			"attached_to_field": attached_to_field,
		}
	)
	file_doc.insert(ignore_permissions=True)

	field_updated = False
	if _as_bool(set_on_field, 0):
		if not (attached_to_doctype and attached_to_name and attached_to_field):
			frappe.throw(
				_(
					"attached_to_doctype, attached_to_name, and attached_to_field are required when set_on_field is enabled."
				)
			)
		if (attached_to_doctype, attached_to_field) not in ALLOWED_MEDIA_TARGET_FIELDS:
			frappe.throw(
				_("Setting field {0}.{1} via upload_lms_media is not allowed.").format(
					attached_to_doctype, attached_to_field
				)
			)
		target_doc = frappe.get_doc(attached_to_doctype, attached_to_name)
		target_doc.set(attached_to_field, file_doc.file_url)
		target_doc.save(ignore_permissions=True)
		field_updated = True

	return {
		"file_name": file_doc.file_name,
		"file_url": file_doc.file_url,
		"file_doc": file_doc.name,
		"is_private": file_doc.is_private,
		"size": len(raw_bytes),
		"field_updated": field_updated,
	}


@frappe.whitelist()
def upsert_course(
	title: str,
	name: str | None = None,
	category: str | None = None,
	tags: str | list | None = None,
	short_introduction: str | None = None,
	description: str | None = None,
	image: str | None = None,
	video_link: str | None = None,
	published: int | bool | None = None,
	featured: int | bool | None = None,
	upcoming: int | bool | None = None,
	disable_self_learning: int | bool | None = None,
	paid_course: int | bool | None = None,
	paid_certificate: int | bool | None = None,
	enable_certification: int | bool | None = None,
	course_price: float | int | None = None,
	currency: str | None = None,
	evaluator: str | None = None,
	timezone: str | None = None,
	instructors: list | str | None = None,
	related_courses: list | str | None = None,
	chapters: list | str | None = None,
	replace_chapters: int | bool = 0,
) -> dict:
	"""Create or update an LMS Course and optionally upsert its chapters & lessons atomically."""
	title = str(title or "").strip()
	if not title and not name:
		frappe.throw(_("Course title or existing name is required."))

	target_name = name or frappe.db.get_value("LMS Course", {"title": title}, "name")
	_require_course_access(target_name)

	instructors_list = _split_list_value(instructors)
	related_list = _split_list_value(related_courses)
	chapters_data = _parse_json_arg(chapters, "chapters", list)

	sp_name = f"upsert_course_{frappe.generate_hash(length=6)}"
	frappe.db.savepoint(sp_name)
	try:
		custom_name = None
		if target_name:
			doc = frappe.get_doc("LMS Course", target_name)
		else:
			doc = frappe.new_doc("LMS Course")
			doc.title = title
			if not generate_slug(title, "LMS Course").strip("-"):
				custom_name = f"course-{frappe.generate_hash(length=6)}"

		if title:
			doc.title = title
		if category is not None:
			doc.category = _ensure_category(category)
		if tags is not None:
			doc.tags = ",".join(_split_list_value(tags)) if isinstance(tags, list) else str(tags)
		if short_introduction is not None:
			doc.short_introduction = short_introduction
		elif not target_name and not doc.short_introduction:
			doc.short_introduction = doc.title
		if description is not None:
			doc.description = description
		elif not target_name and not doc.description:
			doc.description = doc.short_introduction or doc.title
		if image is not None:
			doc.image = validate_image(_validate_file_ref(image) or "")
		if video_link is not None:
			doc.video_link = video_link
		if published is not None:
			doc.published = _as_bool(published)
		if featured is not None:
			doc.featured = _as_bool(featured)
		if upcoming is not None:
			doc.upcoming = _as_bool(upcoming)
		if disable_self_learning is not None:
			doc.disable_self_learning = _as_bool(disable_self_learning)
		if paid_course is not None:
			doc.paid_course = _as_bool(paid_course)
		if paid_certificate is not None:
			doc.paid_certificate = _as_bool(paid_certificate)
		if enable_certification is not None:
			doc.enable_certification = _as_bool(enable_certification)
		if course_price is not None:
			doc.course_price = flt(course_price)
		if currency is not None:
			doc.currency = currency
		if evaluator is not None:
			doc.evaluator = _ensure_course_evaluator(evaluator) if evaluator else evaluator
		if timezone is not None:
			doc.timezone = timezone

		if instructors is not None:
			doc.set("instructors", [])
			for inst in instructors_list:
				doc.append("instructors", {"instructor": _ensure_instructor_exists(inst)})
		elif not target_name:
			doc.append("instructors", {"instructor": frappe.session.user})

		if related_courses is not None:
			doc.set("related_courses", [])
			for rel in related_list:
				if not frappe.db.exists("LMS Course", rel):
					frappe.throw(_("Related course {0} does not exist.").format(rel))
				doc.append("related_courses", {"course": rel})

		# Remove any dangling Chapter Reference entries that point to deleted chapters.
		valid_refs = [r.chapter for r in doc.chapters if frappe.db.exists("Course Chapter", r.chapter)]
		if len(valid_refs) != len(doc.chapters):
			doc.set("chapters", [{"chapter": ch} for ch in valid_refs])

		_save_with_optional_name(doc, custom_name)

		upserted_chapters = []
		if chapters_data is not None:
			if _as_bool(replace_chapters, 0):
				doc.reload()
				doc.set("chapters", [])
				doc.save(ignore_permissions=True)

			for ch_cfg in chapters_data:
				if not isinstance(ch_cfg, dict):
					frappe.throw(_("Each item in chapters must be an object."))
				ch_res = upsert_chapter_lessons(
					course=doc.name,
					chapter_title=ch_cfg.get("title") or "",
					chapter_name=ch_cfg.get("name"),
					lessons=ch_cfg.get("lessons"),
					is_scorm_package=ch_cfg.get("is_scorm_package", 0),
					replace_lessons=ch_cfg.get("replace_lessons", 0),
				)
				upserted_chapters.append(ch_res)

		doc.reload()
		return {
			"course": doc.name,
			"title": doc.title,
			"published": doc.published,
			"chapters_count": len(doc.chapters),
			"upserted_chapters": upserted_chapters,
		}
	except Exception:
		frappe.db.rollback(save_point=sp_name)
		raise


@frappe.whitelist()
def upsert_chapter_lessons(
	course: str,
	chapter_title: str,
	lessons: list | str | None = None,
	chapter_name: str | None = None,
	is_scorm_package: int | bool = 0,
	replace_lessons: int | bool = 0,
) -> dict:
	"""Create or update a Course Chapter and atomically link it + its Course Lessons."""
	_require_course_access(course)
	lessons_data = _parse_json_arg(lessons, "lessons", list)

	sp_name = f"upsert_ch_{frappe.generate_hash(length=6)}"
	frappe.db.savepoint(sp_name)
	try:
		target_chapter = chapter_name or frappe.db.get_value(
			"Course Chapter", {"course": course, "title": str(chapter_title).strip()}, "name"
		)
		if target_chapter:
			ch_doc = frappe.get_doc("Course Chapter", target_chapter)
			if ch_doc.course != course:
				frappe.throw(_("Chapter {0} belongs to a different course.").format(target_chapter))
			if chapter_title:
				ch_doc.title = str(chapter_title).strip()
			ch_doc.is_scorm_package = _as_bool(is_scorm_package, ch_doc.is_scorm_package)
			ch_doc.save(ignore_permissions=True)
		else:
			if not str(chapter_title or "").strip():
				frappe.throw(_("chapter_title is required when creating a new chapter."))
			ch_doc = frappe.new_doc("Course Chapter")
			ch_doc.course = course
			ch_doc.title = str(chapter_title).strip()
			ch_doc.is_scorm_package = _as_bool(is_scorm_package, 0)
			ch_doc.insert(ignore_permissions=True)

		_ensure_chapter_linked(course, ch_doc.name)

		upserted_lessons = []
		if lessons_data is not None:
			if _as_bool(replace_lessons, 0):
				ch_doc.reload()
				ch_doc.set("lessons", [])
				ch_doc.save(ignore_permissions=True)

			for l_cfg in lessons_data:
				if not isinstance(l_cfg, dict):
					frappe.throw(_("Each lesson entry must be an object."))
				l_res = upsert_lesson(
					course=course,
					chapter=ch_doc.name,
					title=l_cfg.get("title") or "",
					name=l_cfg.get("name"),
					content=l_cfg.get("content"),
					blocks=l_cfg.get("blocks"),
					body=l_cfg.get("body"),
					youtube=l_cfg.get("youtube"),
					quiz_id=l_cfg.get("quiz_id"),
					assignment=l_cfg.get("assignment"),
					include_in_preview=l_cfg.get("include_in_preview"),
					instructor_notes=l_cfg.get("instructor_notes"),
					instructor_content=l_cfg.get("instructor_content"),
				)
				upserted_lessons.append(l_res)

		ch_doc.reload()
		return {
			"chapter": ch_doc.name,
			"title": ch_doc.title,
			"course": course,
			"lessons_count": len(ch_doc.lessons),
			"lessons": upserted_lessons,
		}
	except Exception:
		frappe.db.rollback(save_point=sp_name)
		raise


@frappe.whitelist()
def upsert_lesson(
	course: str,
	chapter: str,
	title: str,
	name: str | None = None,
	content: str | None = None,
	blocks: list | str | None = None,
	body: str | None = None,
	youtube: str | None = None,
	quiz_id: str | None = None,
	assignment: str | None = None,
	include_in_preview: int | bool | None = None,
	instructor_notes: str | None = None,
	instructor_content: str | None = None,
) -> dict:
	"""Create or update a Course Lesson, linking Lesson Reference atomically."""
	_require_course_access(course)
	if not frappe.db.exists("Course Chapter", {"name": chapter, "course": course}):
		frappe.throw(_("Chapter {0} does not belong to course {1}.").format(chapter, course))

	blocks_list = _parse_json_arg(blocks, "blocks", list)
	title = str(title or "").strip()

	target_lesson = name or frappe.db.get_value(
		"Course Lesson", {"course": course, "chapter": chapter, "title": title}, "name"
	)

	sp_name = f"upsert_ls_{frappe.generate_hash(length=6)}"
	frappe.db.savepoint(sp_name)
	try:
		if target_lesson:
			l_doc = frappe.get_doc("Course Lesson", target_lesson)
			if title:
				l_doc.title = title
		else:
			if not title:
				frappe.throw(_("Lesson title is required when creating a new lesson."))
			idx = frappe.db.count("Lesson Reference", {"parent": chapter}) + 1
			new_name = add_lesson(title, chapter, course, idx)
			l_doc = frappe.get_doc("Course Lesson", new_name)

		existing_blocks = (
			get_editorjs_blocks(l_doc.content)
			if (l_doc.content and content is None and blocks_list is None)
			else None
		)
		built_content = _build_editorjs_content(
			content=content,
			blocks=blocks_list if blocks_list is not None else existing_blocks,
			quiz=quiz_id,
			assignment=assignment,
		)
		if built_content is not None:
			l_doc.content = built_content
		if body is not None:
			l_doc.body = body
		if youtube is not None:
			l_doc.youtube = youtube
		if quiz_id is not None:
			l_doc.quiz_id = quiz_id
		if include_in_preview is not None:
			l_doc.include_in_preview = _as_bool(include_in_preview)
		if instructor_notes is not None:
			l_doc.instructor_notes = instructor_notes
		if instructor_content is not None:
			l_doc.instructor_content = _build_editorjs_content(content=instructor_content)

		l_doc.save(ignore_permissions=True)
		_ensure_chapter_linked(course, chapter)
		_ensure_lesson_linked(chapter, l_doc.name)

		return {
			"lesson": l_doc.name,
			"title": l_doc.title,
			"chapter": chapter,
			"course": course,
			"include_in_preview": l_doc.include_in_preview,
		}
	except Exception:
		frappe.db.rollback(save_point=sp_name)
		raise


@frappe.whitelist()
def reorder_curriculum(
	course: str,
	chapter_order: list | str | None = None,
	lesson_orders: dict | str | None = None,
) -> dict:
	"""Reorder existing chapters or lessons without deleting unmentioned items."""
	_require_course_access(course)
	ch_order = _parse_json_arg(chapter_order, "chapter_order", list)
	ls_orders = _parse_json_arg(lesson_orders, "lesson_orders", dict)

	if ch_order is not None:
		course_doc = frappe.get_doc("LMS Course", course)
		existing = [r.chapter for r in course_doc.chapters]
		if set(ch_order) != set(existing) or len(ch_order) != len(existing):
			frappe.throw(_("chapter_order must contain the exact existing chapters of the course."))
		course_doc.set("chapters", [{"chapter": ch} for ch in ch_order])
		course_doc.save(ignore_permissions=True)

	if ls_orders is not None:
		for ch_name, l_order in ls_orders.items():
			if not frappe.db.exists("Course Chapter", {"name": ch_name, "course": course}):
				frappe.throw(_("Invalid chapter {0} for course {1}.").format(ch_name, course))
			ch_doc = frappe.get_doc("Course Chapter", ch_name)
			existing_lessons = [r.lesson for r in ch_doc.lessons]
			if set(l_order) != set(existing_lessons) or len(l_order) != len(existing_lessons):
				frappe.throw(_("Lesson list for chapter {0} must match existing lessons.").format(ch_name))
			ch_doc.set("lessons", [{"lesson": ls} for ls in l_order])
			ch_doc.save(ignore_permissions=True)

	return {"course": course, "reordered": True}


@frappe.whitelist()
def upsert_program(
	title: str,
	published: int | bool | None = None,
	enforce_course_order: int | bool | None = None,
	courses: list | str | None = None,
	members: list | str | None = None,
	replace_courses: int | bool = 0,
	name: str | None = None,
) -> dict:
	"""Create or update an LMS Program with courses and members idempotently."""
	_require_roles(["Moderator", "Course Creator", "System Manager"])
	title = str(title or "").strip()
	target = name or frappe.db.get_value("LMS Program", {"title": title}, "name")

	if target:
		doc = frappe.get_doc("LMS Program", target)
		if title:
			doc.title = title
	else:
		if not title:
			frappe.throw(_("Program title is required."))
		doc = frappe.new_doc("LMS Program")
		doc.title = title

	if published is not None:
		doc.published = _as_bool(published)
	if enforce_course_order is not None:
		doc.enforce_course_order = _as_bool(enforce_course_order)

	course_list = _split_list_value(courses) if courses is not None else None
	if course_list is not None:
		if _as_bool(replace_courses, 0):
			doc.set("program_courses", [])
		existing_courses = {r.course for r in doc.program_courses}
		for c_name in course_list:
			if not frappe.db.exists("LMS Course", c_name):
				frappe.throw(_("Course {0} does not exist.").format(c_name), frappe.DoesNotExistError)
			if c_name not in existing_courses:
				doc.append("program_courses", {"course": c_name})
				existing_courses.add(c_name)

	member_list = _split_list_value(members) if members is not None else None
	if member_list is not None:
		existing_members = {r.member for r in doc.program_members}
		for m_email in member_list:
			if not frappe.db.exists("User", m_email):
				frappe.throw(_("User {0} does not exist.").format(m_email), frappe.DoesNotExistError)
			if m_email not in existing_members:
				doc.append("program_members", {"member": m_email})
				existing_members.add(m_email)

	doc.save(ignore_permissions=True)
	return {
		"program": doc.name,
		"title": doc.title,
		"published": doc.published,
		"enforce_course_order": doc.enforce_course_order,
		"course_count": doc.course_count,
		"member_count": doc.member_count,
		"url": frappe.utils.get_url(f"/lms/programs/{quote(doc.name)}"),
		"programs_url": frappe.utils.get_url("/lms/programs"),
	}


@frappe.whitelist()
def list_programs(published: int | bool | None = None, limit: int = 50) -> dict:
	"""List LMS Programs with their courses, member counts, and shareable URLs."""
	_require_roles(["Moderator", "Course Creator", "System Manager", "LMS Student"])
	filters = {}
	if published is not None:
		filters["published"] = _as_bool(published)
	rows = frappe.get_all(
		"LMS Program",
		filters=filters,
		fields=["name", "title", "published", "enforce_course_order", "course_count", "member_count"],
		order_by="modified desc",
		limit_page_length=cint(limit) or 50,
	)
	for r in rows:
		r["courses"] = frappe.get_all("LMS Program Course", filters={"parent": r["name"]}, pluck="course", order_by="idx asc")
		r["url"] = frappe.utils.get_url(f"/lms/programs/{quote(r['name'])}")
	return {"programs": rows, "count": len(rows)}


@frappe.whitelist()
def upsert_batch(
	title: str,
	start_date: str | None = None,
	end_date: str | None = None,
	start_time: str | None = None,
	end_time: str | None = None,
	timezone: str | None = None,
	seat_count: int | None = None,
	allow_self_enrollment: int | bool | None = None,
	published: int | bool | None = None,
	category: str | None = None,
	medium: str | None = None,
	conferencing_provider: str | None = None,
	description: str | None = None,
	batch_details: str | None = None,
	meta_image: str | None = None,
	video_link: str | None = None,
	paid_batch: int | bool | None = None,
	amount: float | int | None = None,
	amount_usd: float | int | None = None,
	currency: str | None = None,
	evaluation_end_date: str | None = None,
	courses: list | str | None = None,
	instructors: list | str | None = None,
	assessments: list | str | None = None,
	timetable: list | str | None = None,
	replace_courses: int | bool = 0,
	slug: str | None = None,
	name: str | None = None,
) -> dict:
	"""Create or update an LMS Batch along with its linked courses, instructors, and assessments."""
	title = str(title or "").strip()
	target = name or frappe.db.get_value("LMS Batch", {"title": title}, "name")
	_require_batch_access(target)

	courses_data = _parse_list_or_json(courses, "courses")
	instructors_list = _split_list_value(instructors) if instructors is not None else None
	assessments_data = _parse_json_arg(assessments, "assessments", list)
	timetable_data = _parse_json_arg(timetable, "timetable", list)

	clean_slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", str(slug or "").strip()).strip("-").lower() if slug else None
	custom_name = None
	if target:
		if clean_slug and clean_slug != target:
			if frappe.db.exists("LMS Batch", clean_slug):
				frappe.throw(_("Batch {0} already exists.").format(clean_slug))
			target = frappe.rename_doc("LMS Batch", target, clean_slug, merge=False)
		doc = frappe.get_doc("LMS Batch", target)
		if title:
			doc.title = title
	else:
		if not title or not start_date or not end_date or not start_time or not end_time or not timezone:
			frappe.throw(
				_(
					"title, start_date, end_date, start_time, end_time, and timezone are required to create a batch."
				)
			)
		doc = frappe.new_doc("LMS Batch")
		doc.title = title
		if clean_slug:
			if frappe.db.exists("LMS Batch", clean_slug):
				frappe.throw(_("Batch {0} already exists.").format(clean_slug))
			custom_name = clean_slug
		elif not generate_slug(title, "LMS Batch").strip("-"):
			custom_name = f"batch-{frappe.generate_hash(length=6)}"
		doc.description = description or batch_details or title
		doc.batch_details = batch_details or description or title

	if start_date is not None:
		doc.start_date = start_date
	if end_date is not None:
		doc.end_date = end_date
	if start_time is not None:
		doc.start_time = start_time
	if end_time is not None:
		doc.end_time = end_time
	if timezone is not None:
		doc.timezone = timezone
	if seat_count is not None:
		doc.seat_count = cint(seat_count)
	if allow_self_enrollment is not None:
		doc.allow_self_enrollment = _as_bool(allow_self_enrollment)
	if published is not None:
		doc.published = _as_bool(published)
	if category is not None:
		doc.category = _ensure_category(category)
	if medium is not None:
		doc.medium = medium
	if conferencing_provider is not None:
		doc.conferencing_provider = conferencing_provider
	if description is not None:
		doc.description = description
	if batch_details is not None:
		doc.batch_details = batch_details
	if meta_image is not None:
		doc.meta_image = _validate_file_ref(meta_image)
	if video_link is not None:
		doc.video_link = video_link
	if paid_batch is not None:
		doc.paid_batch = _as_bool(paid_batch)
	if amount is not None:
		doc.amount = flt(amount)
	if amount_usd is not None:
		doc.amount_usd = flt(amount_usd)
	if currency is not None:
		doc.currency = currency
	if evaluation_end_date is not None:
		doc.evaluation_end_date = evaluation_end_date

	if courses_data is not None:
		if not isinstance(courses_data, list):
			courses_data = _split_list_value(courses_data)
		if _as_bool(replace_courses, 0):
			doc.set("courses", [])
		existing_c = {r.course for r in doc.courses}
		for item in courses_data:
			c_id = item.get("course") if isinstance(item, dict) else str(item).strip()
			evaluator_id = item.get("evaluator") if isinstance(item, dict) else None
			if not frappe.db.exists("LMS Course", c_id):
				frappe.throw(_("Course {0} does not exist.").format(c_id), frappe.DoesNotExistError)
			if c_id not in existing_c:
				row = {"course": c_id}
				if evaluator_id:
					row["evaluator"] = evaluator_id
				doc.append("courses", row)
				existing_c.add(c_id)

	if instructors_list is not None:
		doc.set("instructors", [])
		for inst in instructors_list:
			doc.append("instructors", {"instructor": _ensure_instructor_exists(inst)})
	elif not target:
		doc.append("instructors", {"instructor": frappe.session.user})

	if assessments_data is not None:
		doc.set("assessment", [])
		for a in assessments_data:
			doc.append("assessment", a)

	if timetable_data is not None:
		doc.set("timetable", [])
		for t in timetable_data:
			doc.append("timetable", t)

	_save_with_optional_name(doc, custom_name)
	return {
		"batch": doc.name,
		"title": doc.title,
		"published": doc.published,
		"allow_self_enrollment": doc.allow_self_enrollment,
		"paid_batch": doc.paid_batch,
		"amount": doc.amount,
		"amount_usd": getattr(doc, "amount_usd", 0),
		"currency": doc.currency,
		"courses": [r.course for r in doc.courses],
		"url": frappe.utils.get_url(f"/lms/batches/{quote(doc.name)}"),
	}


@frappe.whitelist()
def list_batches(published: int | bool | None = None, limit: int = 50) -> dict:
	"""List LMS Batches with enrollment settings, pricing, and shareable URLs."""
	_require_roles(["Moderator", "Course Creator", "System Manager", "LMS Student"])
	filters = {}
	if published is not None:
		filters["published"] = _as_bool(published)
	rows = frappe.get_all(
		"LMS Batch",
		filters=filters,
		fields=[
			"name",
			"title",
			"published",
			"allow_self_enrollment",
			"start_date",
			"end_date",
			"seat_count",
			"paid_batch",
			"amount",
			"amount_usd",
			"currency",
		],
		order_by="start_date desc",
		limit_page_length=cint(limit) or 50,
	)
	for r in rows:
		r["courses"] = frappe.get_all("Batch Course", filters={"parent": r["name"]}, pluck="course", order_by="idx asc")
		r["url"] = frappe.utils.get_url(f"/lms/batches/{quote(r['name'])}")
	return {"batches": rows, "count": len(rows)}


@frappe.whitelist()
def upsert_live_class(
	title: str,
	date: str,
	time: str,
	duration: int,
	timezone: str,
	host: str,
	batch_name: str | None = None,
	description: str | None = None,
	start_url: str | None = None,
	join_url: str | None = None,
	conferencing_provider: str | None = None,
	google_meet_account: str | None = None,
	zoom_account: str | None = None,
	create_calendar_event: int | bool = 1,
	name: str | None = None,
) -> dict:
	"""Create or update an LMS Live Class (supports manual links without Google Calendar)."""
	_require_batch_access(batch_name)
	_ensure_instructor_exists(host)
	if start_url:
		start_url = _validate_external_link(start_url)
	if join_url:
		join_url = _validate_external_link(join_url)

	doc = frappe.get_doc("LMS Live Class", name) if name else frappe.new_doc("LMS Live Class")
	doc.update(
		{
			"title": str(title).strip(),
			"date": date,
			"time": time,
			"duration": cint(duration),
			"timezone": timezone,
			"host": host,
			"batch_name": batch_name,
			"description": description,
			"start_url": start_url,
			"join_url": join_url,
			"conferencing_provider": conferencing_provider,
			"google_meet_account": google_meet_account,
			"zoom_account": zoom_account,
		}
	)

	if doc.is_new() and conferencing_provider != "Google Meet":
		has_gcal = bool(
			frappe.db.get_value("Google Calendar", {"user": frappe.session.user, "enable": 1}, "name")
		)
		if not _as_bool(create_calendar_event, 1) or not has_gcal:
			doc.flags.skip_calendar_event = True

	doc.save(ignore_permissions=True)
	return {
		"live_class": doc.name,
		"title": doc.title,
		"batch_name": doc.batch_name,
		"calendar_event": doc.event,
		"join_url": doc.join_url,
	}


@frappe.whitelist()
def list_live_class_attendance(live_class: str) -> dict:
	"""List attendance participants (and batch roster status) for an LMS Live Class."""
	if not frappe.db.exists("LMS Live Class", live_class):
		frappe.throw(_("Live class {0} does not exist.").format(live_class), frappe.DoesNotExistError)
	batch_name = frappe.db.get_value("LMS Live Class", live_class, "batch_name")
	_require_batch_access(batch_name)
	from lms.lms.api import get_live_class_attendance_sheet

	return get_live_class_attendance_sheet(live_class)


@frappe.whitelist()
def record_live_class_attendance(
	live_class: str,
	attendees: list | str,
	replace: int | bool = 0,
) -> dict:
	"""Record or update student attendance on an LMS Live Class (for Google Meet / manual streams)."""
	if not frappe.db.exists("LMS Live Class", live_class):
		frappe.throw(_("Live class {0} does not exist.").format(live_class), frappe.DoesNotExistError)
	cls = frappe.get_doc("LMS Live Class", live_class)
	_require_batch_access(cls.batch_name)

	parsed = _parse_list_or_json(attendees, "attendees")
	if not isinstance(parsed, list):
		parsed = _split_list_value(parsed)

	if _as_bool(replace, 0):
		for existing in frappe.get_all("LMS Live Class Participant", filters={"live_class": live_class}, pluck="name"):
			frappe.delete_doc("LMS Live Class Participant", existing, ignore_permissions=True)

	records = []
	for item in parsed:
		if isinstance(item, dict):
			records.append(
				{
					"member": item.get("member") or item.get("email"),
					"present": item.get("present", 1),
					"duration": item.get("duration", cls.duration),
					"joined_at": item.get("joined_at"),
					"left_at": item.get("left_at"),
				}
			)
		else:
			records.append({"member": str(item).strip(), "present": 1, "duration": cls.duration})

	from lms.lms.api import save_live_class_attendance

	return save_live_class_attendance(live_class=live_class, records=records)


@frappe.whitelist()
def upsert_quiz(
	title: str,
	questions: list | str | None = None,
	course: str | None = None,
	lesson: str | None = None,
	passing_percentage: int = 70,
	max_attempts: int = 0,
	duration: str | None = None,
	show_answers: int | bool = 1,
	show_submission_history: int | bool = 1,
	shuffle_questions: int | bool = 0,
	limit_questions_to: int = 0,
	enable_negative_marking: int | bool = 0,
	marks_to_cut: int = 0,
	attach_to_lesson: int | bool = 1,
	replace_questions: int | bool = 0,
	name: str | None = None,
) -> dict:
	"""Create or update an LMS Quiz with its LMS Questions and optionally attach to a lesson."""
	if course:
		_require_course_access(course)
	else:
		_require_roles(["Moderator", "Course Creator", "Batch Evaluator", "System Manager"])

	questions_data = _parse_json_arg(questions, "questions", list)

	sp_name = f"upsert_quiz_{frappe.generate_hash(length=6)}"
	frappe.db.savepoint(sp_name)
	try:
		custom_name = None
		target = name or frappe.db.get_value("LMS Quiz", {"title": str(title).strip()}, "name")
		if target:
			quiz_doc = frappe.get_doc("LMS Quiz", target)
		else:
			quiz_doc = frappe.new_doc("LMS Quiz")
			if not generate_slug(str(title).strip(), "LMS Quiz").strip("-"):
				custom_name = f"quiz-{frappe.generate_hash(length=6)}"

		quiz_doc.title = str(title).strip()
		if course is not None:
			quiz_doc.course = course
		if lesson is not None:
			quiz_doc.lesson = lesson
		quiz_doc.passing_percentage = cint(passing_percentage)
		quiz_doc.max_attempts = cint(max_attempts)
		if duration is not None:
			quiz_doc.duration = duration
		quiz_doc.show_answers = _as_bool(show_answers, 1)
		quiz_doc.show_submission_history = _as_bool(show_submission_history, 1)
		quiz_doc.shuffle_questions = _as_bool(shuffle_questions, 0)
		quiz_doc.limit_questions_to = cint(limit_questions_to)
		quiz_doc.enable_negative_marking = _as_bool(enable_negative_marking, 0)
		quiz_doc.marks_to_cut = cint(marks_to_cut)

		if questions_data is not None:
			if _as_bool(replace_questions, 0):
				quiz_doc.set("questions", [])
			existing_q = {r.question for r in quiz_doc.questions}

			for q_cfg in questions_data:
				if isinstance(q_cfg, str):
					q_name = q_cfg
					q_marks = 1
				elif isinstance(q_cfg, dict):
					q_marks = cint(q_cfg.get("marks", 1))
					if q_cfg.get("name") and not q_cfg.get("question"):
						q_name = q_cfg["name"]
					else:
						q_doc = (
							frappe.get_doc("LMS Question", q_cfg["name"])
							if q_cfg.get("name")
							else frappe.new_doc("LMS Question")
						)
						q_type = q_cfg.get("type") or "Choices"
						q_doc.question = q_cfg.get("question")
						q_doc.type = q_type
						q_doc.multiple = _as_bool(q_cfg.get("multiple"), 0)

						if q_type == "Choices":
							opts = q_cfg.get("options") or []
							for idx in range(1, 11):
								opt = opts[idx - 1] if idx <= len(opts) else None
								if isinstance(opt, dict):
									q_doc.set(f"option_{idx}", opt.get("text") or opt.get("option"))
									q_doc.set(f"is_correct_{idx}", _as_bool(opt.get("is_correct"), 0))
									q_doc.set(f"explanation_{idx}", opt.get("explanation"))
								else:
									q_doc.set(f"option_{idx}", opt)
									q_doc.set(f"is_correct_{idx}", 0)
									q_doc.set(f"explanation_{idx}", None)
						elif q_type == "User Input":
							possibilities = q_cfg.get("possibilities") or []
							for idx in range(1, 11):
								q_doc.set(
									f"possibility_{idx}",
									possibilities[idx - 1] if idx <= len(possibilities) else None,
								)
						q_doc.save(ignore_permissions=True)
						q_name = q_doc.name
				else:
					frappe.throw(_("Invalid question item in quiz."))

				if q_name not in existing_q:
					quiz_doc.append("questions", {"question": q_name, "marks": max(1, q_marks)})
					existing_q.add(q_name)

		_save_with_optional_name(quiz_doc, custom_name)

		if lesson and _as_bool(attach_to_lesson, 1):
			l_doc = frappe.get_doc("Course Lesson", lesson)
			l_doc.quiz_id = quiz_doc.name
			l_doc.content = _build_editorjs_content(
				blocks=get_editorjs_blocks(l_doc.content),
				quiz=quiz_doc.name,
			)
			l_doc.save(ignore_permissions=True)

		return {
			"quiz": quiz_doc.name,
			"title": quiz_doc.title,
			"total_marks": quiz_doc.total_marks,
			"passing_percentage": quiz_doc.passing_percentage,
			"question_count": len(quiz_doc.questions),
		}
	except Exception:
		frappe.db.rollback(save_point=sp_name)
		raise


@frappe.whitelist()
def upsert_assignment(
	title: str,
	question: str,
	type: str = "Text",
	course: str | None = None,
	lesson: str | None = None,
	grade_assignment: int | bool = 0,
	show_answer: int | bool = 0,
	answer: str | None = None,
	attach_to_lesson: int | bool = 1,
	name: str | None = None,
) -> dict:
	"""Create or update an LMS Assignment (homework) and optionally embed it into a lesson."""
	if course:
		_require_course_access(course)
	else:
		_require_roles(STAFF_ROLES)

	if type not in ("Document", "PDF", "URL", "Image", "Text"):
		frappe.throw(_("Invalid assignment type: {0}").format(type))

	target = name or frappe.db.get_value(
		"LMS Assignment",
		{"title": str(title).strip(), **({"course": course} if course else {})},
		"name",
	)
	doc = frappe.get_doc("LMS Assignment", target) if target else frappe.new_doc("LMS Assignment")

	doc.update(
		{
			"title": str(title).strip(),
			"question": question,
			"type": type,
			"course": course,
			"grade_assignment": _as_bool(grade_assignment, 0),
			"show_answer": _as_bool(show_answer, 0),
			"answer": answer,
		}
	)
	doc.save(ignore_permissions=True)

	if lesson and _as_bool(attach_to_lesson, 1):
		l_doc = frappe.get_doc("Course Lesson", lesson)
		l_doc.content = _build_editorjs_content(
			blocks=get_editorjs_blocks(l_doc.content),
			assignment=doc.name,
		)
		l_doc.save(ignore_permissions=True)

	return {
		"assignment": doc.name,
		"title": doc.title,
		"type": doc.type,
		"course": doc.course,
	}


@frappe.whitelist()
def list_assignment_submissions(
	assignment: str | None = None,
	course: str | None = None,
	member: str | None = None,
	status: str | None = None,
	limit: int = 100,
) -> dict:
	"""List LMS Assignment Submission records for staff review and grading."""
	_require_roles(STAFF_ROLES)
	filters = {}
	if assignment:
		filters["assignment"] = assignment
	if course:
		filters["course"] = course
	if member:
		filters["member"] = member
	if status:
		filters["status"] = status

	rows = frappe.get_all(
		"LMS Assignment Submission",
		filters=filters,
		fields=[
			"name",
			"assignment",
			"assignment_title",
			"course",
			"member",
			"member_name",
			"type",
			"status",
			"answer",
			"assignment_attachment",
			"comments",
			"creation",
			"modified",
		],
		order_by="creation desc",
		limit_page_length=max(1, min(cint(limit), 500)),
	)
	return {"submissions": rows, "count": len(rows)}


@frappe.whitelist()
def grade_assignment_submission(
	submission: str,
	status: str,
	comments: str | None = None,
) -> dict:
	"""Grade an LMS Assignment Submission (Pass, Fail, Not Graded)."""
	_require_roles(STAFF_ROLES)
	if status not in ("Pass", "Fail", "Not Graded"):
		frappe.throw(_("Invalid grading status: {0}").format(status))

	doc = frappe.get_doc("LMS Assignment Submission", submission)
	doc.status = status
	if comments is not None:
		doc.comments = comments
	doc.evaluator = frappe.session.user
	doc.save(ignore_permissions=True)
	return {"submission": doc.name, "status": doc.status, "member": doc.member}


@frappe.whitelist()
def list_badges(
	enabled: int | bool | None = None,
	event: str | None = None,
	reference_doctype: str | None = None,
) -> dict:
	"""List LMS Badges with rule configuration and assignment counts."""
	_require_roles(STAFF_ROLES)
	filters = {}
	if enabled is not None:
		filters["enabled"] = _as_bool(enabled, 1)
	if event:
		filters["event"] = event
	if reference_doctype:
		filters["reference_doctype"] = reference_doctype

	badges = frappe.get_all(
		"LMS Badge",
		filters=filters,
		fields=[
			"name",
			"title",
			"description",
			"image",
			"reference_doctype",
			"event",
			"user_field",
			"field_to_check",
			"condition",
			"grant_only_once",
			"enabled",
		],
		order_by="modified desc",
	)
	counts = {
		row.badge: row.count
		for row in frappe.get_all(
			"LMS Badge Assignment",
			fields=["badge", {"COUNT": "name", "as": "count"}],
			group_by="badge",
		)
	}
	for row in badges:
		row["assignment_count"] = counts.get(row["name"], 0)
	return {"badges": badges, "count": len(badges)}


@frappe.whitelist()
def upsert_badge(
	title: str,
	description: str | None = None,
	image: str | None = None,
	reference_doctype: str = "LMS Course",
	event: str = "Manual Assignment",
	user_field: str = "owner",
	condition: str | None = None,
	field_to_check: str | None = None,
	grant_only_once: int | bool = 1,
	enabled: int | bool = 1,
	name: str | None = None,
) -> dict:
	"""Create or update an LMS Badge with validated image, user_field, and condition."""
	_require_roles(ADMIN_ROLES)
	if event not in ("New", "Value Change", "Manual Assignment"):
		frappe.throw(_("Invalid badge event: {0}").format(event))
	if not frappe.db.exists("DocType", reference_doctype):
		frappe.throw(_("Reference DocType {0} does not exist.").format(reference_doctype), frappe.DoesNotExistError)

	target = name or frappe.db.get_value("LMS Badge", {"title": str(title).strip()}, "name")
	doc = frappe.get_doc("LMS Badge", target) if target else frappe.new_doc("LMS Badge")

	safe_image = _validate_file_ref(image) if image is not None else doc.image
	if not safe_image:
		frappe.throw(_("Badge image is required."))

	final_description = description if description is not None else doc.description
	if not final_description:
		frappe.throw(_("Badge description is required."))

	if condition is not None:
		cond_value = condition
	elif target and doc.condition is not None:
		cond_value = doc.condition
	else:
		cond_value = "{}" if event == "Manual Assignment" else "True"

	if event == "Manual Assignment" and cond_value:
		try:
			parsed_cond = json.loads(cond_value)
			if not isinstance(parsed_cond, dict):
				frappe.throw(_("Condition must be a JSON object for Manual Assignment."))
		except ValueError:
			frappe.throw(_("Condition must be in valid JSON format."))
	elif cond_value:
		try:
			compile(cond_value, "<string>", "eval")
		except Exception:
			frappe.throw(_("Condition must be valid python code."))

	doc.update(
		{
			"title": str(title).strip(),
			"description": final_description,
			"image": safe_image,
			"reference_doctype": reference_doctype,
			"event": event,
			"user_field": user_field,
			"field_to_check": field_to_check,
			"condition": cond_value,
			"grant_only_once": _as_bool(grant_only_once, 1),
			"enabled": _as_bool(enabled, 1),
		}
	)
	doc.save(ignore_permissions=True)
	return {"badge": doc.name, "title": doc.title, "description": doc.description, "event": doc.event, "enabled": doc.enabled}


@frappe.whitelist()
def rename_badge(
	old_name: str,
	new_title: str,
	description: str | None = None,
	condition: str | None = None,
) -> dict:
	"""Rename an LMS Badge (updates both doc.name and title) and optionally update description/condition."""
	_require_roles(ADMIN_ROLES)
	old_name = str(old_name or "").strip()
	new_title = str(new_title or "").strip()
	if not old_name or not new_title:
		frappe.throw(_("old_name and new_title are required."))
	if not frappe.db.exists("LMS Badge", old_name):
		frappe.throw(_("Badge {0} does not exist.").format(old_name), frappe.DoesNotExistError)

	target_name = old_name
	if old_name != new_title:
		if frappe.db.exists("LMS Badge", new_title):
			frappe.throw(_("Badge {0} already exists.").format(new_title))
		target_name = frappe.rename_doc("LMS Badge", old_name, new_title, merge=False)

	doc = frappe.get_doc("LMS Badge", target_name)
	doc.title = new_title
	if description is not None:
		doc.description = description
	if condition is not None:
		doc.condition = condition
	doc.save(ignore_permissions=True)
	return {"badge": doc.name, "title": doc.title, "description": doc.description, "condition": doc.condition}


@frappe.whitelist()
def delete_badge(badge: str) -> dict:
	"""Delete an LMS Badge (and its assignments if needed)."""
	_require_roles(ADMIN_ROLES)
	if not frappe.db.exists("LMS Badge", badge):
		frappe.throw(_("Badge {0} does not exist.").format(badge), frappe.DoesNotExistError)
	for ba in frappe.get_all("LMS Badge Assignment", filters={"badge": badge}, pluck="name"):
		frappe.delete_doc("LMS Badge Assignment", ba, ignore_permissions=True)
	frappe.delete_doc("LMS Badge", badge, ignore_permissions=True)
	return {"deleted": badge}


@frappe.whitelist()
def award_badge(badge: str, members: list | str) -> dict:
	"""Award an LMS Badge directly to one or more member emails."""
	_require_roles(STAFF_ROLES)
	badge_doc = frappe.get_doc("LMS Badge", badge)
	member_list = _split_list_value(members)
	if not member_list:
		frappe.throw(_("At least one member email is required."))

	awarded = []
	skipped = []
	for email in member_list:
		if not frappe.db.exists("User", email):
			frappe.throw(_("User {0} does not exist.").format(email), frappe.DoesNotExistError)
		if badge_doc.event == "Manual Assignment":
			if badge_doc.grant_only_once and frappe.db.exists(
				"LMS Badge Assignment", {"badge": badge_doc.name, "member": email}
			):
				skipped.append(email)
				continue
			assignment = frappe.new_doc("LMS Badge Assignment")
			assignment.update(
				{
					"badge": badge_doc.name,
					"member": email,
					"issued_on": frappe.utils.now(),
				}
			)
			assignment.flags.ignore_criteria_validation = True
			assignment.save(ignore_permissions=True)
			awarded.append({"member": email, "assignment": assignment.name})
		else:
			assignment_name = award_badge_doc(badge_doc, email)
			if assignment_name:
				awarded.append({"member": email, "assignment": assignment_name})
			else:
				skipped.append(email)

	return {"badge": badge_doc.name, "awarded": awarded, "skipped": skipped}


@frappe.whitelist()
def evaluate_badge(badge: str) -> dict:
	"""Evaluate a badge rule against existing records and award all qualifying members."""
	_require_roles(STAFF_ROLES)
	badge_doc = frappe.get_doc("LMS Badge", badge)
	if not badge_doc.enabled:
		frappe.throw(_("Badge {0} is disabled.").format(badge_doc.name))

	awarded = []
	skipped = []
	evaluated_count = 0

	if badge_doc.event == "Manual Assignment":
		filters = json.loads(badge_doc.condition or "{}")
		docs = frappe.get_all(
			badge_doc.reference_doctype,
			filters=filters,
			fields=["name", badge_doc.user_field],
		)
		evaluated_count = len(docs)
		for row in docs:
			member = row.get(badge_doc.user_field)
			if not member:
				continue
			if badge_doc.grant_only_once and frappe.db.exists(
				"LMS Badge Assignment", {"badge": badge_doc.name, "member": member}
			):
				skipped.append(member)
				continue
			assignment = frappe.new_doc("LMS Badge Assignment")
			assignment.update(
				{
					"badge": badge_doc.name,
					"member": member,
					"issued_on": frappe.utils.now(),
				}
			)
			assignment.flags.ignore_criteria_validation = True
			assignment.save(ignore_permissions=True)
			awarded.append({"member": member, "assignment": assignment.name})
	else:
		names = frappe.get_all(badge_doc.reference_doctype, pluck="name")
		evaluated_count = len(names)
		for doc_name in names:
			ref_doc = frappe.get_doc(badge_doc.reference_doctype, doc_name)
			member = ref_doc.get(badge_doc.user_field)
			if not member:
				continue
			if badge_doc.condition and not eval_condition(ref_doc, badge_doc.condition):
				continue
			assignment_name = award_badge_doc(badge_doc, member)
			if assignment_name:
				awarded.append({"member": member, "assignment": assignment_name})
			else:
				skipped.append(member)

	return {
		"badge": badge_doc.name,
		"event": badge_doc.event,
		"evaluated_count": evaluated_count,
		"awarded": awarded,
		"skipped": skipped,
	}


@frappe.whitelist()
def list_badge_assignments(
	badge: str | None = None,
	member: str | None = None,
	limit: int = 100,
) -> dict:
	"""List LMS Badge Assignment records filtered by badge and/or member."""
	_require_roles(STAFF_ROLES)
	filters = {}
	if badge:
		filters["badge"] = badge
	if member:
		filters["member"] = member

	rows = frappe.get_all(
		"LMS Badge Assignment",
		filters=filters,
		fields=["name", "badge", "member", "issued_on", "creation"],
		order_by="issued_on desc, creation desc",
		limit_page_length=max(1, min(cint(limit), 500)),
	)
	return {"assignments": rows, "count": len(rows)}


@frappe.whitelist()
def revoke_badge_assignment(
	assignment: str | None = None,
	badge: str | None = None,
	member: str | None = None,
) -> dict:
	"""Revoke an LMS Badge Assignment by ID or by (badge, member) pair."""
	_require_roles(ADMIN_ROLES)
	if assignment:
		frappe.delete_doc("LMS Badge Assignment", assignment, ignore_permissions=True)
		return {"revoked": [assignment]}

	if not (badge and member):
		frappe.throw(_("Provide either assignment or both badge and member."))

	names = frappe.get_all(
		"LMS Badge Assignment",
		filters={"badge": badge, "member": member},
		pluck="name",
	)
	for row_name in names:
		frappe.delete_doc("LMS Badge Assignment", row_name, ignore_permissions=True)
	return {"revoked": names}


@frappe.whitelist()
def upsert_coupon(
	code: str,
	discount_type: str = "Percentage",
	percentage_discount: int | float = 0,
	fixed_amount_discount: int | float = 0,
	applicable_items: list | str | None = None,
	expires_on: str | None = None,
	usage_limit: int = 0,
	enabled: int | bool = 1,
	name: str | None = None,
) -> dict:
	"""Create or update an LMS Coupon linked to one or more courses or batches."""
	_require_roles(STAFF_ROLES)
	normalized_code = str(code or "").strip().upper()
	if not normalized_code:
		frappe.throw(_("Coupon code is required."))

	if discount_type not in ("Percentage", "Fixed Amount"):
		frappe.throw(_("discount_type must be 'Percentage' or 'Fixed Amount'."))
	if discount_type == "Percentage" and not (0 < cint(percentage_discount) <= 100):
		frappe.throw(_("percentage_discount must be between 1 and 100."))
	if discount_type == "Fixed Amount" and cint(fixed_amount_discount) <= 0:
		frappe.throw(_("fixed_amount_discount must be greater than 0."))

	items = _parse_json_arg(applicable_items, "applicable_items", list)
	target = name or frappe.db.get_value("LMS Coupon", {"code": normalized_code}, "name")
	doc = frappe.get_doc("LMS Coupon", target) if target else frappe.new_doc("LMS Coupon")

	doc.code = normalized_code
	doc.discount_type = discount_type
	doc.percentage_discount = cint(percentage_discount) if discount_type == "Percentage" else 0
	doc.fixed_amount_discount = cint(fixed_amount_discount) if discount_type == "Fixed Amount" else 0
	doc.expires_on = expires_on
	doc.usage_limit = cint(usage_limit)
	doc.enabled = _as_bool(enabled, 1)

	if items is not None:
		doc.set("applicable_items", [])
		for item in items:
			if not isinstance(item, dict):
				frappe.throw(_("Each applicable item must specify reference_doctype and reference_name."))
			ref_dt = item.get("reference_doctype")
			ref_name = item.get("reference_name")
			if ref_dt not in ("LMS Course", "LMS Batch") or not frappe.db.exists(ref_dt, ref_name):
				frappe.throw(_("Invalid coupon target: {0} {1}").format(ref_dt, ref_name))
			doc.append("applicable_items", {"reference_doctype": ref_dt, "reference_name": ref_name})

	doc.save(ignore_permissions=True)
	return {
		"coupon": doc.name,
		"code": doc.code,
		"discount_type": doc.discount_type,
		"enabled": doc.enabled,
		"items_count": len(doc.applicable_items),
	}


@frappe.whitelist()
def upsert_programming_exercise(
	title: str,
	problem_statement: str,
	language: str = "Python",
	test_cases: list | str | None = None,
	name: str | None = None,
) -> dict:
	"""Create or update an LMS Programming Exercise with its test cases."""
	_require_roles(STAFF_ROLES)
	if language not in ("Python", "JavaScript", "Rust", "Go"):
		frappe.throw(_("Unsupported language: {0}").format(language))

	cases = _parse_json_arg(test_cases, "test_cases", list)
	target = name or frappe.db.get_value("LMS Programming Exercise", {"title": str(title).strip()}, "name")
	doc = (
		frappe.get_doc("LMS Programming Exercise", target)
		if target
		else frappe.new_doc("LMS Programming Exercise")
	)
	doc.title = str(title).strip()
	doc.problem_statement = problem_statement
	doc.language = language
	if cases is not None:
		doc.set("test_cases", [])
		for tc in cases:
			doc.append(
				"test_cases",
				{"input": tc.get("input", ""), "expected_output": tc.get("expected_output", "")},
			)
	doc.save(ignore_permissions=True)
	return {"exercise": doc.name, "title": doc.title, "test_cases_count": len(doc.test_cases)}


@frappe.whitelist()
def enroll_students(
	students: list | str,
	courses: list | str | None = None,
	batches: list | str | None = None,
	programs: list | str | None = None,
	create_missing_users: int | bool = 1,
	send_welcome_email: int | bool = 0,
) -> dict:
	"""Create/ensure student accounts and enroll them idempotently in courses, batches, and programs."""
	_require_roles(STAFF_ROLES)

	student_items = _parse_list_or_json(students, "students") or []

	course_list = _split_list_value(courses)
	batch_list = _split_list_value(batches)
	program_list = _split_list_value(programs)

	for c in course_list:
		if not frappe.db.exists("LMS Course", c):
			frappe.throw(_("Course {0} does not exist.").format(c), frappe.DoesNotExistError)
	for b in batch_list:
		if not frappe.db.exists("LMS Batch", b):
			frappe.throw(_("Batch {0} does not exist.").format(b), frappe.DoesNotExistError)
	for p in program_list:
		if not frappe.db.exists("LMS Program", p):
			frappe.throw(_("Program {0} does not exist.").format(p), frappe.DoesNotExistError)

	created_users = []
	enrolled_courses = []
	enrolled_batches = []
	enrolled_programs = []

	for item in student_items:
		if isinstance(item, str):
			s_cfg = {"email": item}
		elif isinstance(item, dict):
			s_cfg = item
		else:
			frappe.throw(_("Each student entry must be an email string or object."))

		email = str(s_cfg.get("email") or "").strip().lower()
		validate_email_address(email, True)

		if not frappe.db.exists("User", email):
			if not _as_bool(create_missing_users, 1):
				frappe.throw(_("Student {0} does not exist.").format(email), frappe.DoesNotExistError)
			user_doc = create_user(
				email=email,
				first_name=s_cfg.get("first_name") or email.split("@")[0],
				last_name=s_cfg.get("last_name") or "",
				full_name=s_cfg.get("full_name"),
				roles=["LMS Student"],
			)
			if s_cfg.get("language"):
				frappe.db.set_value("User", user_doc.name, "language", s_cfg["language"])
			if s_cfg.get("phone"):
				frappe.db.set_value("User", user_doc.name, "mobile_no", s_cfg["phone"])
			if _as_bool(send_welcome_email, 0):
				user_doc.send_welcome_mail_to_user()
			created_users.append(user_doc.name)
		else:
			user_doc = frappe.get_doc("User", email)
			if "LMS Student" not in {r.role for r in user_doc.roles}:
				user_doc.add_roles("LMS Student")

		for c in set(course_list + _split_list_value(s_cfg.get("courses"))):
			if not frappe.db.exists("LMS Course", c):
				frappe.throw(_("Course {0} does not exist.").format(c), frappe.DoesNotExistError)
			if not frappe.db.exists("LMS Enrollment", {"course": c, "member": email}):
				enr = frappe.new_doc("LMS Enrollment")
				enr.course = c
				enr.member = email
				enr.member_type = "Student"
				enr.role = "Member"
				enr.save(ignore_permissions=True)
				enrolled_courses.append({"member": email, "course": c})

		for b in set(batch_list + _split_list_value(s_cfg.get("batches"))):
			if not frappe.db.exists("LMS Batch", b):
				frappe.throw(_("Batch {0} does not exist.").format(b), frappe.DoesNotExistError)
			if not frappe.db.exists("LMS Batch Enrollment", {"batch": b, "member": email}):
				benr = frappe.new_doc("LMS Batch Enrollment")
				benr.batch = b
				benr.member = email
				benr.save(ignore_permissions=True)
				enrolled_batches.append({"member": email, "batch": b})

		for p in set(program_list + _split_list_value(s_cfg.get("programs"))):
			if not frappe.db.exists("LMS Program", p):
				frappe.throw(_("Program {0} does not exist.").format(p), frappe.DoesNotExistError)
			if not frappe.db.exists("LMS Program Member", {"parent": p, "member": email}):
				p_doc = frappe.get_doc("LMS Program", p)
				p_doc.append("program_members", {"member": email})
				p_doc.save(ignore_permissions=True)
				enrolled_programs.append({"member": email, "program": p})

	return {
		"created_users": created_users,
		"enrolled_courses": enrolled_courses,
		"enrolled_batches": enrolled_batches,
		"enrolled_programs": enrolled_programs,
	}


@frappe.whitelist()
def list_certificate_templates(include_disabled: int | bool = 0) -> dict:
	"""List Print Format templates available for LMS Certificate."""
	_require_roles(STAFF_ROLES)
	filters = {"doc_type": "LMS Certificate"}
	if not _as_bool(include_disabled, 0):
		filters["disabled"] = 0
	rows = frappe.get_all(
		"Print Format",
		filters=filters,
		fields=[
			"name",
			"standard",
			"disabled",
			"default_print_language",
			"print_format_type",
			"modified",
		],
		order_by="modified desc",
	)
	return {"templates": rows, "count": len(rows)}


@frappe.whitelist()
def upsert_certificate_template(
	name: str,
	html: str,
	css: str | None = None,
	default_print_language: str = "ar",
	disabled: int | bool = 0,
) -> dict:
	"""Create or update a custom Jinja Print Format template for LMS Certificate."""
	_require_roles(ADMIN_ROLES)
	template_name = str(name or "").strip()
	if not template_name:
		frappe.throw(_("Template name is required."))
	if not html or not str(html).strip():
		frappe.throw(_("Template HTML is required."))

	if frappe.db.exists("Print Format", template_name):
		doc = frappe.get_doc("Print Format", template_name)
		if doc.standard == "Yes":
			frappe.throw(_("Cannot overwrite standard Print Format '{0}'. Choose a custom name.").format(template_name))
	else:
		doc = frappe.new_doc("Print Format")
		doc.name = template_name

	doc.update(
		{
			"doc_type": "LMS Certificate",
			"module": "LMS",
			"standard": "No",
			"custom_format": 1,
			"print_format_type": "Jinja",
			"default_print_language": default_print_language or "ar",
			"disabled": _as_bool(disabled, 0),
			"html": html,
			**({"css": css} if css is not None else {}),
		}
	)
	doc.save(ignore_permissions=True)
	return {
		"template": doc.name,
		"doc_type": doc.doc_type,
		"default_print_language": doc.default_print_language,
		"disabled": doc.disabled,
	}


@frappe.whitelist()
def issue_certificate(
	member: str,
	issue_date: str | None = None,
	template: str | None = None,
	course: str | None = None,
	batch_name: str | None = None,
	expiry_date: str | None = None,
	published: int | bool = 1,
) -> dict:
	"""Issue or update an LMS Certificate using the default Certificate print format if omitted."""
	_require_roles(["Moderator", "Batch Evaluator"])
	if not course and not batch_name:
		frappe.throw(_("Either course or batch_name is required."))
	if not frappe.db.exists("User", member):
		frappe.throw(_("Member {0} does not exist.").format(member), frappe.DoesNotExistError)
	if course and not frappe.db.exists("LMS Course", course):
		frappe.throw(_("Course {0} does not exist.").format(course), frappe.DoesNotExistError)
	if batch_name and not frappe.db.exists("LMS Batch", batch_name):
		frappe.throw(_("Batch {0} does not exist.").format(batch_name), frappe.DoesNotExistError)

	_ensure_course_evaluator(frappe.session.user)
	tpl = template or get_default_certificate_template()
	if not tpl:
		frappe.throw(_("No Certificate Print Format found."))

	cert_name = save_certificate_details(
		member=member,
		issue_date=issue_date or nowdate(),
		template=tpl,
		course=course,
		batch_name=batch_name,
		expiry_date=expiry_date,
		published=bool(_as_bool(published, 1)),
	)
	evaluator_name = frappe.db.get_value("LMS Certificate", cert_name, "evaluator")
	return {
		"certificate": cert_name,
		"member": member,
		"course": course,
		"batch_name": batch_name,
		"evaluator": evaluator_name,
	}


@frappe.whitelist()
def list_certificates(
	member: str | None = None,
	course: str | None = None,
	batch_name: str | None = None,
	published: int | bool | None = None,
	limit: int = 100,
) -> dict:
	"""List issued LMS Certificate records filtered by member, course, batch, or published state."""
	_require_roles(STAFF_ROLES)
	filters = {}
	if member:
		filters["member"] = member
	if course:
		filters["course"] = course
	if batch_name:
		filters["batch_name"] = batch_name
	if published is not None:
		filters["published"] = _as_bool(published, 1)

	rows = frappe.get_all(
		"LMS Certificate",
		filters=filters,
		fields=[
			"name",
			"member",
			"member_name",
			"course",
			"course_title",
			"batch_name",
			"batch_title",
			"template",
			"issue_date",
			"expiry_date",
			"evaluator",
			"published",
		],
		order_by="issue_date desc, creation desc",
		limit_page_length=max(1, min(cint(limit), 500)),
	)
	return {"certificates": rows, "count": len(rows)}


@frappe.whitelist()
def revoke_certificate(certificate: str) -> dict:
	"""Delete/revoke an issued LMS Certificate by name."""
	_require_roles(ADMIN_ROLES)
	frappe.delete_doc("LMS Certificate", certificate, ignore_permissions=True)
	return {"revoked": certificate}


def _resolve_certificate_template(doc, template: str | None = None, language: str | None = None) -> str:
	if template:
		return template
	if language:
		lang_code = language.strip().lower()
		if lang_code.startswith("ar") and frappe.db.exists("Print Format", "شهادة إتمام - عربي (Landscape)"):
			return "شهادة إتمام - عربي (Landscape)"
		if lang_code.startswith("en") and frappe.db.exists("Print Format", "Certificate of Completion - EN (Landscape)"):
			return "Certificate of Completion - EN (Landscape)"
		matching = frappe.db.get_value(
			"Print Format",
			{"doc_type": "LMS Certificate", "default_print_language": lang_code, "disabled": 0},
			"name",
		)
		if matching:
			return matching
	return doc.template or get_default_certificate_template()


def _render_certificate_pdf_bytes(
	doc,
	print_format: str,
	color_space: str = "CMYK",
	language: str | None = None,
) -> tuple[bytes, str]:
	import weasyprint

	prev_lang = getattr(frappe.local, "lang", None)
	try:
		if language:
			frappe.local.lang = language.strip().lower()
		html = frappe.get_print(
			"LMS Certificate",
			doc.name,
			print_format=print_format,
			as_pdf=False,
		)
	finally:
		if language and prev_lang is not None:
			frappe.local.lang = prev_lang

	pdf_bytes = weasyprint.HTML(string=html, base_url=frappe.utils.get_url()).write_pdf()

	requested_cs = (color_space or "CMYK").strip().upper()
	actual_cs = "RGB"
	if requested_cs == "CMYK":
		gs_bin = shutil.which("gs")
		if not gs_bin:
			frappe.throw(_("Ghostscript (gs) is required on the server to convert PDFs to CMYK."))
		with tempfile.TemporaryDirectory() as tmpdir:
			in_path = os.path.join(tmpdir, "in.pdf")
			out_path = os.path.join(tmpdir, "out_cmyk.pdf")
			with open(in_path, "wb") as f:
				f.write(pdf_bytes)
			subprocess.run(
				[
					gs_bin,
					"-dSAFER",
					"-dBATCH",
					"-dNOPAUSE",
					"-sDEVICE=pdfwrite",
					"-sColorConversionStrategy=CMYK",
					"-dProcessColorModel=/DeviceCMYK",
					f"-sOutputFile={out_path}",
					in_path,
				],
				check=True,
				capture_output=True,
			)
			with open(out_path, "rb") as f:
				pdf_bytes = f.read()
			actual_cs = "CMYK"

	return pdf_bytes, actual_cs


@frappe.whitelist()
def export_certificate_pdf(
	certificate: str,
	template: str | None = None,
	color_space: str = "CMYK",
	language: str | None = None,
) -> dict:
	"""Render an LMS Certificate to printable CMYK PDF (base64) in the requested language."""
	_require_roles(STAFF_ROLES)
	doc = frappe.get_doc("LMS Certificate", certificate)
	print_format = _resolve_certificate_template(doc, template=template, language=language)
	pdf_bytes, actual_cs = _render_certificate_pdf_bytes(
		doc,
		print_format=print_format,
		color_space=color_space,
		language=language,
	)

	return {
		"certificate": doc.name,
		"template": print_format,
		"language": language or frappe.db.get_value("Print Format", print_format, "default_print_language") or "en",
		"color_space": actual_cs,
		"filename": f"{doc.name}.pdf",
		"size_bytes": len(pdf_bytes),
		"content_base64": base64.b64encode(pdf_bytes).decode("ascii"),
	}


@frappe.whitelist()
def upsert_meta_tags(meta_type: str, route: str, meta_tags: dict | list | str) -> dict:
	"""Create or update Website Route Meta tags for a course, batch, or custom LMS route."""
	_require_roles(STAFF_ROLES)
	validate_meta_data_permissions(meta_type)

	parsed = _parse_json_arg(meta_tags, "meta_tags")
	if isinstance(parsed, dict):
		normalized = [{"key": str(k).strip(), "value": v} for k, v in parsed.items()]
	elif isinstance(parsed, list):
		normalized = [dict(row) for row in parsed]
	else:
		frappe.throw(_("meta_tags must be a dict or list of {key, value} objects."))

	validate_meta_tags(normalized)
	parent_name = f"{meta_type}/{str(route).strip().lstrip('/')}"

	if frappe.db.exists("Website Route Meta", parent_name):
		doc = frappe.get_doc("Website Route Meta", parent_name)
	else:
		doc = frappe.new_doc("Website Route Meta")
		doc.update({"__newname": parent_name})

	by_key = {row.key: row for row in doc.meta_tags}
	for tag in normalized:
		key = str(tag.get("key") or "").strip()
		if not key:
			continue
		val = tag.get("value")
		if key in by_key:
			if not val:
				doc.meta_tags.remove(by_key[key])
			else:
				by_key[key].value = val
		elif val:
			doc.append("meta_tags", {"key": key, "value": val})

	if doc.meta_tags:
		doc.save(ignore_permissions=True)
	elif not doc.is_new():
		frappe.delete_doc("Website Route Meta", parent_name, ignore_permissions=True)

	return {
		"route": parent_name,
		"meta_tags": [{"key": r.key, "value": r.value} for r in doc.meta_tags] if doc.meta_tags else [],
	}


@frappe.whitelist()
def update_lms_config(
	lms_settings: dict | str | None = None,
	website_settings: dict | str | None = None,
	system_settings: dict | str | None = None,
	enable_currencies: list | str | None = None,
) -> dict:
	"""Safely update allowlisted LMS, Website, and System settings plus enabled currencies."""
	_require_roles(ADMIN_ROLES)

	lms_cfg = _parse_json_arg(lms_settings, "lms_settings", dict)
	web_cfg = _parse_json_arg(website_settings, "website_settings", dict)
	sys_cfg = _parse_json_arg(system_settings, "system_settings", dict)
	currencies = _split_list_value(enable_currencies)

	updated = {"lms_settings": [], "website_settings": [], "system_settings": [], "currencies": []}

	for cur in currencies:
		if not frappe.db.exists("Currency", cur):
			frappe.throw(_("Currency {0} does not exist.").format(cur), frappe.DoesNotExistError)
		frappe.db.set_value("Currency", cur, "enabled", 1)
		updated["currencies"].append(cur)

	if lms_cfg:
		disallowed = set(lms_cfg) - ALLOWED_LMS_SETTINGS_FIELDS
		if disallowed:
			frappe.throw(_("Disallowed LMS Settings fields: {0}").format(", ".join(sorted(disallowed))))
		doc = frappe.get_doc("LMS Settings")
		for k, v in lms_cfg.items():
			doc.set(k, _validate_file_ref(v) if k == "meta_image" else v)
		doc.save(ignore_permissions=True)
		updated["lms_settings"] = sorted(lms_cfg)

	if web_cfg:
		disallowed = set(web_cfg) - ALLOWED_WEBSITE_SETTINGS_FIELDS
		if disallowed:
			frappe.throw(_("Disallowed Website Settings fields: {0}").format(", ".join(sorted(disallowed))))
		for k, v in web_cfg.items():
			val = _validate_file_ref(v) if k in {"app_logo", "favicon", "footer_logo"} else v
			frappe.db.set_single_value("Website Settings", k, val)
		updated["website_settings"] = sorted(web_cfg)

	if sys_cfg:
		disallowed = set(sys_cfg) - ALLOWED_SYSTEM_SETTINGS_FIELDS
		if disallowed:
			frappe.throw(_("Disallowed System Settings fields: {0}").format(", ".join(sorted(disallowed))))
		for k, v in sys_cfg.items():
			frappe.db.set_single_value("System Settings", k, v)
		updated["system_settings"] = sorted(sys_cfg)

	frappe.clear_cache()
	return updated


@frappe.whitelist(methods=["GET", "POST"])
def get_csv_templates() -> dict:
	"""Return canonical CSV column headers for Courses, Batches, and Students."""
	_require_roles(STAFF_ROLES)
	return {
		"courses": {
			"required": ["title"],
			"columns": [
				"name",
				"title",
				"category",
				"tags",
				"published",
				"featured",
				"upcoming",
				"short_introduction",
				"description",
				"paid_course",
				"course_price",
				"currency",
				"enable_certification",
				"paid_certificate",
				"evaluator",
				"timezone",
				"image",
				"video_link",
				"instructors",
			],
		},
		"batches": {
			"required": ["title", "start_date", "end_date", "start_time", "end_time", "timezone"],
			"columns": [
				"name",
				"title",
				"published",
				"start_date",
				"end_date",
				"start_time",
				"end_time",
				"timezone",
				"seat_count",
				"allow_self_enrollment",
				"category",
				"medium",
				"paid_batch",
				"amount",
				"currency",
				"description",
				"courses",
				"instructors",
			],
		},
		"students": {
			"required": ["email"],
			"columns": [
				"email",
				"first_name",
				"last_name",
				"full_name",
				"language",
				"phone",
				"courses",
				"batches",
				"programs",
			],
		},
	}


def _parse_csv_rows(csv_text: str, header_map: dict[str, str]) -> list[tuple[int, dict]]:
	text = str(csv_text or "").lstrip("\ufeff").strip()
	if not text:
		frappe.throw(_("CSV content is empty."))

	reader = csv.DictReader(io.StringIO(text))
	if not reader.fieldnames:
		frappe.throw(_("CSV header row is missing."))

	rows = []
	for row_idx, raw_row in enumerate(reader, start=2):
		normalized = {}
		for raw_key, raw_val in raw_row.items():
			if raw_key is None:
				continue
			clean_key = raw_key.strip()
			mapped = header_map.get(clean_key) or header_map.get(clean_key.lower())
			if mapped and raw_val is not None and str(raw_val).strip() != "":
				normalized[mapped] = str(raw_val).strip()
		if normalized:
			rows.append((row_idx, normalized))

	if not rows:
		frappe.throw(_("CSV contains no data rows."))
	if len(rows) > MAX_CSV_ROWS:
		frappe.throw(_("CSV exceeds the maximum {0} rows per import.").format(MAX_CSV_ROWS))
	return rows


def _run_csv_import(
	rows: list[tuple[int, dict]], row_handler, dry_run: int | bool, atomic: int | bool
) -> dict:
	dry = _as_bool(dry_run, 0)
	is_atomic = _as_bool(atomic, 1)
	sp_name = f"csv_imp_{frappe.generate_hash(length=6)}"
	frappe.db.savepoint(sp_name)

	results = []
	errors = []
	try:
		for row_num, row_data in rows:
			row_sp = f"csv_row_{row_num}_{frappe.generate_hash(length=4)}"
			frappe.db.savepoint(row_sp)
			try:
				results.append({"row": row_num, **row_handler(row_data)})
			except Exception as exc:
				frappe.db.rollback(save_point=row_sp)
				errors.append({"row": row_num, "error": str(exc)})
				if is_atomic and not dry:
					raise

		if dry:
			frappe.db.rollback(save_point=sp_name)
	except Exception:
		frappe.db.rollback(save_point=sp_name)
		return {
			"dry_run": bool(dry),
			"atomic": bool(is_atomic),
			"committed": False,
			"processed": len(results),
			"failed": len(errors),
			"results": [],
			"errors": errors,
		}

	return {
		"dry_run": bool(dry),
		"atomic": bool(is_atomic),
		"committed": not dry and not (is_atomic and errors),
		"processed": len(results),
		"failed": len(errors),
		"results": results,
		"errors": errors,
	}


@frappe.whitelist()
def import_courses_csv(csv_text: str, dry_run: int | bool = 0, atomic: int | bool = 1) -> dict:
	"""Import or update LMS Courses (and optional JSON chapters) from CSV text."""
	_require_roles(["Moderator", "Course Creator", "System Manager"])
	rows = _parse_csv_rows(csv_text, COURSE_CSV_HEADER_MAP)

	def handle_row(r: dict) -> dict:
		instructors = r.get("instructors") or r.get("instructor")
		return upsert_course(
			name=r.get("name"),
			title=r.get("title") or "",
			category=r.get("category"),
			tags=r.get("tags"),
			short_introduction=r.get("short_introduction"),
			description=r.get("description"),
			image=r.get("image"),
			video_link=r.get("video_link"),
			published=r.get("published"),
			featured=r.get("featured"),
			upcoming=r.get("upcoming"),
			disable_self_learning=r.get("disable_self_learning"),
			paid_course=r.get("paid_course"),
			paid_certificate=r.get("paid_certificate"),
			enable_certification=r.get("enable_certification"),
			course_price=r.get("course_price"),
			currency=r.get("currency"),
			evaluator=r.get("evaluator"),
			timezone=r.get("timezone"),
			instructors=instructors,
			chapters=r.get("chapters"),
		)

	return _run_csv_import(rows, handle_row, dry_run, atomic)


@frappe.whitelist()
def import_batches_csv(csv_text: str, dry_run: int | bool = 0, atomic: int | bool = 1) -> dict:
	"""Import or update LMS Batches from CSV text (supports Arabic Data Import headers)."""
	_require_roles(["Moderator", "Batch Evaluator", "Course Creator", "System Manager"])
	rows = _parse_csv_rows(csv_text, BATCH_CSV_HEADER_MAP)

	def handle_row(r: dict) -> dict:
		instructors = r.get("instructors") or r.get("instructor")
		return upsert_batch(
			name=r.get("name"),
			title=r.get("title") or "",
			start_date=r.get("start_date"),
			end_date=r.get("end_date"),
			start_time=r.get("start_time"),
			end_time=r.get("end_time"),
			timezone=r.get("timezone"),
			seat_count=r.get("seat_count"),
			allow_self_enrollment=r.get("allow_self_enrollment"),
			published=r.get("published"),
			category=r.get("category"),
			medium=r.get("medium"),
			conferencing_provider=r.get("conferencing_provider"),
			description=r.get("description"),
			batch_details=r.get("batch_details"),
			meta_image=r.get("meta_image"),
			video_link=r.get("video_link"),
			paid_batch=r.get("paid_batch"),
			amount=r.get("amount"),
			currency=r.get("currency"),
			evaluation_end_date=r.get("evaluation_end_date"),
			courses=r.get("courses"),
			instructors=instructors,
		)

	return _run_csv_import(rows, handle_row, dry_run, atomic)


@frappe.whitelist()
def import_students_csv(
	csv_text: str,
	create_missing_users: int | bool = 1,
	send_welcome_email: int | bool = 0,
	dry_run: int | bool = 0,
	atomic: int | bool = 1,
) -> dict:
	"""Import students from CSV text and enroll them into courses, batches, and programs."""
	_require_roles(STAFF_ROLES)
	rows = _parse_csv_rows(csv_text, STUDENT_CSV_HEADER_MAP)

	def handle_row(r: dict) -> dict:
		return enroll_students(
			students=[r],
			create_missing_users=create_missing_users,
			send_welcome_email=send_welcome_email,
		)

	return _run_csv_import(rows, handle_row, dry_run, atomic)


@frappe.whitelist()
def export_import_template(
	doctype: str = "LMS Course",
	file_type: str = "XLSX",
	export_records: str = "blank_template",
	with_hints: int | bool = 1,
) -> dict:
	"""Generate a predefined CSV, XLSX, or ODS import template with field types, options, and examples."""
	_require_roles(ADMIN_ROLES)
	from lms.lms.data_import_templates import download_template

	download_template(
		doctype=doctype,
		export_records=export_records,
		file_type=file_type,
		with_hints=with_hints,
	)
	content = frappe.local.response.filecontent
	if isinstance(content, str):
		content = content.encode("utf-8")
	return {
		"doctype": doctype,
		"file_type": file_type.upper(),
		"filename": frappe.local.response.filename,
		"size_bytes": len(content),
		"content_base64": base64.b64encode(content).decode("ascii"),
	}
