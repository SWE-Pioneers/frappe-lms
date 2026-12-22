# Copyright (c) 2026, SWE Pioneers and contributors
# For license information, please see license.txt

import base64
import json

import frappe
from frappe.core.doctype.user.user import generate_keys
from frappe.mcp import protocol
from frappe.tests.test_api import make_request
from frappe.utils import add_days, get_test_client, nowdate

from lms.lms import mcp_tools
from lms.lms.test_helpers import BaseTestUtils
from lms.lms.utils import get_editorjs_blocks

PNG_1X1_B64 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="


class TestMCPTools(BaseTestUtils):
	def setUp(self):
		super().setUp()
		self.moderator = self._create_user(
			"mcp.mod@example.com",
			"MCP",
			"Moderator",
			["Moderator", "Course Creator", "Batch Evaluator", "System Manager"],
			user_type="System User",
		)
		self.instructor2 = self._create_user(
			"mcp.inst2@example.com",
			"Other",
			"Instructor",
			["Course Creator"],
			user_type="System User",
		)
		self.student = self._create_user(
			"mcp.student@example.com",
			"MCP",
			"Student",
			["LMS Student"],
			user_type="Website User",
		)
		frappe.set_user(self.moderator.name)

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def test_permission_boundaries_reject_students_and_non_owners(self):
		course_res = mcp_tools.upsert_course(title="MCP Owned Course", published=1)
		self.cleanup_items.append(("LMS Course", course_res["course"]))

		frappe.set_user(self.student.name)
		for fn, kwargs in (
			(mcp_tools.get_lms_admin_overview, {}),
			(mcp_tools.upsert_course, {"title": "Unauthorized Course"}),
			(mcp_tools.upload_lms_media, {"filename": "x.png", "content_base64": PNG_1X1_B64}),
			(mcp_tools.upsert_program, {"title": "Unauthorized Program"}),
			(mcp_tools.upsert_coupon, {"code": "HACK50", "percentage_discount": 50}),
			(mcp_tools.enroll_students, {"students": [self.student.name], "courses": [course_res["course"]]}),
			(mcp_tools.import_courses_csv, {"csv_text": "title\nBad"}),
			(mcp_tools.update_lms_config, {"enable_currencies": ["LYD"]}),
		):
			with self.assertRaises(frappe.PermissionError):
				fn(**kwargs)

		frappe.set_user(self.instructor2.name)
		with self.assertRaises(frappe.PermissionError):
			mcp_tools.upsert_course(name=course_res["course"], title="Hijacked")

		with self.assertRaises(frappe.PermissionError):
			mcp_tools.upsert_chapter_lessons(course=course_res["course"], chapter_title="Hijacked Chapter")

	def test_upload_lms_media_security_and_attachment(self):
		course_res = mcp_tools.upsert_course(title="MCP Media Course", published=1)
		course_name = course_res["course"]
		self.cleanup_items.append(("LMS Course", course_name))

		# XSS / active extensions blocked
		for bad_name in ("evil.svg", "payload.html", "script.js", ".hidden.png"):
			with self.assertRaises(frappe.ValidationError):
				mcp_tools.upload_lms_media(filename=bad_name, content_base64=PNG_1X1_B64)

		# SSRF URLs blocked
		for bad_url in (
			"http://example.com/a.png",
			"https://127.0.0.1/a.png",
			"https://localhost/a.png",
			"https://169.254.169.254/latest/meta-data",
		):
			with self.assertRaises(frappe.ValidationError):
				mcp_tools.upload_lms_media(filename="a.png", source_url=bad_url)

		# Disallowed set_on_field target blocked
		with self.assertRaises(frappe.ValidationError):
			mcp_tools.upload_lms_media(
				filename="ok.png",
				content_base64=PNG_1X1_B64,
				attached_to_doctype="User",
				attached_to_name=self.moderator.name,
				attached_to_field="email",
				set_on_field=1,
			)

		# Happy path upload + field update
		res = mcp_tools.upload_lms_media(
			filename="cover.png",
			content_base64=PNG_1X1_B64,
			attached_to_doctype="LMS Course",
			attached_to_name=course_name,
			attached_to_field="image",
			set_on_field=1,
		)
		self.cleanup_items.append(("File", res["file_doc"]))
		self.assertTrue(res["field_updated"])
		self.assertTrue(res["file_url"].startswith("/files/"))
		self.assertEqual(frappe.db.get_value("LMS Course", course_name, "image"), res["file_url"])

	def test_curriculum_atomicity_and_reorder(self):
		res = mcp_tools.upsert_course(
			title="MCP Atomic Curriculum",
			category="Accounting",
			published=1,
			chapters=[
				{
					"title": "Chapter One",
					"lessons": [
						{"title": "Lesson 1A", "content": "First paragraph", "include_in_preview": 1},
						{"title": "Lesson 1B", "content": "Second paragraph"},
					],
				},
				{
					"title": "Chapter Two",
					"lessons": [{"title": "Lesson 2A", "content": "Third paragraph"}],
				},
			],
		)
		c_name = res["course"]
		self.cleanup_items.append(("LMS Course", c_name))
		for ch in res["upserted_chapters"]:
			for ls in ch["lessons"]:
				self.cleanup_items.append(("Course Lesson", ls["lesson"]))
			self.cleanup_items.append(("Course Chapter", ch["chapter"]))

		self.assertEqual(res["chapters_count"], 2)
		# Updating course metadata without chapters must preserve existing chapters
		res2 = mcp_tools.upsert_course(name=c_name, title="MCP Atomic Curriculum", featured=1)
		self.assertEqual(res2["chapters_count"], 2)

		# Verify integrity audit reports zero broken or orphan links for this course
		overview = mcp_tools.get_lms_admin_overview()
		curr = mcp_tools.get_course_curriculum(c_name)
		self.assertEqual(curr["course"], c_name)
		self.assertGreaterEqual(len(curr["chapters"]), 1)
		self.assertEqual(overview["integrity"]["broken_chapter_refs"], [])
		self.assertEqual(overview["integrity"]["broken_lesson_refs"], [])

		# Reorder chapters & lessons
		ch1 = res["upserted_chapters"][0]["chapter"]
		ch2 = res["upserted_chapters"][1]["chapter"]
		ls1a = res["upserted_chapters"][0]["lessons"][0]["lesson"]
		ls1b = res["upserted_chapters"][0]["lessons"][1]["lesson"]

		with self.assertRaises(frappe.ValidationError):
			mcp_tools.reorder_curriculum(course=c_name, chapter_order=[ch1])

		mcp_tools.reorder_curriculum(
			course=c_name,
			chapter_order=[ch2, ch1],
			lesson_orders={ch1: [ls1b, ls1a]},
		)
		course_doc = frappe.get_doc("LMS Course", c_name)
		self.assertEqual([r.chapter for r in course_doc.chapters], [ch2, ch1])
		ch1_doc = frappe.get_doc("Course Chapter", ch1)
		self.assertEqual([r.lesson for r in ch1_doc.lessons], [ls1b, ls1a])

		# Arabic-only title course & batch must generate valid non-empty slugs
		ar_course = mcp_tools.upsert_course(title="دورة المحاسبة المتكاملة", published=1)
		self.cleanup_items.append(("LMS Course", ar_course["course"]))
		self.assertTrue(ar_course["course"].startswith("course-"))

		# Rollback check: failing nested lesson creation leaves no dangling course
		with self.assertRaises(frappe.ValidationError):
			mcp_tools.upsert_course(
				title="MCP Should Rollback",
				chapters=[{"title": "Bad Ch", "lessons": ["invalid_non_dict_row"]}],
			)
		self.assertFalse(frappe.db.exists("LMS Course", {"title": "MCP Should Rollback"}))

	def test_programs_batches_quizzes_assignments_badges_coupons_and_enrollments(self):
		mcp_tools.update_lms_config(enable_currencies=["LYD"])
		c_res = mcp_tools.upsert_course(
			title="MCP Full Lifecycle Course",
			published=1,
			paid_course=1,
			course_price=500,
			currency="LYD",
			chapters=[{"title": "Core", "lessons": [{"title": "Intro", "content": "Hello"}]}],
		)
		c_name = c_res["course"]
		ch_name = c_res["upserted_chapters"][0]["chapter"]
		ls_name = c_res["upserted_chapters"][0]["lessons"][0]["lesson"]
		self.cleanup_items.extend(
			[
				("LMS Course", c_name),
				("Course Chapter", ch_name),
				("Course Lesson", ls_name),
			]
		)

		# Program (idempotent re-add)
		prog = mcp_tools.upsert_program(title="MCP Accounting Track", published=1, courses=[c_name])
		self.cleanup_items.append(("LMS Program", prog["program"]))
		prog2 = mcp_tools.upsert_program(title="MCP Accounting Track", courses=[c_name])
		self.assertEqual(prog2["course_count"], 1)

		# Batch + Live Class
		start = nowdate()
		end = add_days(start, 14)
		batch = mcp_tools.upsert_batch(
			title="MCP Cohort 1",
			start_date=start,
			end_date=end,
			start_time="16:30:00",
			end_time="19:00:00",
			timezone="Africa/Tripoli",
			seat_count=25,
			published=1,
			courses=[c_name],
		)
		self.cleanup_items.append(("LMS Batch", batch["batch"]))
		self.assertEqual(batch["courses"], [c_name])

		live = mcp_tools.upsert_live_class(
			title="MCP Kickoff Session",
			date=start,
			time="17:00:00",
			duration=60,
			timezone="Africa/Tripoli",
			host=self.moderator.name,
			batch_name=batch["batch"],
			join_url="https://meet.example.com/mcp-kickoff",
		)
		self.cleanup_items.append(("LMS Live Class", live["live_class"]))
		self.assertEqual(live["join_url"], "https://meet.example.com/mcp-kickoff")
		with self.assertRaises(frappe.ValidationError):
			mcp_tools.upsert_live_class(
				title="Bad Link Session",
				date=start,
				time="18:00:00",
				duration=30,
				timezone="Africa/Tripoli",
				host=self.moderator.name,
				join_url="javascript:alert(1)",
			)

		# Quiz + Questions attached to Lesson
		quiz = mcp_tools.upsert_quiz(
			title="MCP Module Quiz",
			course=c_name,
			lesson=ls_name,
			passing_percentage=60,
			questions=[
				{
					"question": "What is 2+2?",
					"type": "Choices",
					"marks": 5,
					"options": [
						{"text": "3", "is_correct": 0},
						{"text": "4", "is_correct": 1, "explanation": "Basic arithmetic"},
					],
				},
				{
					"question": "Currency code of Libya?",
					"type": "User Input",
					"marks": 5,
					"possibilities": ["LYD"],
				},
			],
		)
		self.cleanup_items.append(("LMS Quiz", quiz["quiz"]))
		for row in frappe.get_doc("LMS Quiz", quiz["quiz"]).questions:
			self.cleanup_items.append(("LMS Question", row.question))
		self.assertEqual(quiz["total_marks"], 10)
		self.assertEqual(frappe.db.get_value("Course Lesson", ls_name, "quiz_id"), quiz["quiz"])

		# Assignment embedded into Lesson
		asg = mcp_tools.upsert_assignment(
			title="MCP Homework 1",
			question="<p>Upload trial balance</p>",
			type="Text",
			course=c_name,
			lesson=ls_name,
		)
		self.cleanup_items.append(("LMS Assignment", asg["assignment"]))
		blocks = get_editorjs_blocks(frappe.db.get_value("Course Lesson", ls_name, "content"))
		self.assertTrue(
			any(
				b.get("type") == "assignment" and b["data"]["assignment"] == asg["assignment"] for b in blocks
			)
		)

		# Programming Exercise
		ex = mcp_tools.upsert_programming_exercise(
			title="MCP Balance Sheet Check",
			problem_statement="<p>Return assets - liabilities</p>",
			language="Python",
			test_cases=[{"input": "100,40", "expected_output": "60"}],
		)
		self.cleanup_items.append(("LMS Programming Exercise", ex["exercise"]))
		self.assertEqual(ex["test_cases_count"], 1)

		# Badge + Award
		img_res = mcp_tools.upload_lms_media(filename="badge.png", content_base64=PNG_1X1_B64)
		self.cleanup_items.append(("File", img_res["file_doc"]))
		badge = mcp_tools.upsert_badge(
			title="MCP Honor Badge",
			description="Awarded for excellence",
			image=img_res["file_url"],
			reference_doctype="LMS Course",
			event="Manual Assignment",
			user_field="owner",
		)
		self.cleanup_items.append(("LMS Badge", badge["badge"]))
		award_res = mcp_tools.award_badge(badge=badge["badge"], members=[self.student.name])
		self.assertEqual(len(award_res["awarded"]), 1)
		self.cleanup_items.append(("LMS Badge Assignment", award_res["awarded"][0]["assignment"]))
		# Second award must skip when grant_only_once=1
		award_res2 = mcp_tools.award_badge(badge=badge["badge"], members=[self.student.name])
		self.assertEqual(award_res2["skipped"], [self.student.name])
		listed = mcp_tools.list_badges()
		self.assertTrue(any(b["name"] == badge["badge"] and b["assignment_count"] == 1 for b in listed["badges"]))
		assigned = mcp_tools.list_badge_assignments(badge=badge["badge"], member=self.student.name)
		self.assertEqual(assigned["count"], 1)
		updated_badge = mcp_tools.upsert_badge(title="MCP Honor Badge", enabled=1)
		self.assertEqual(updated_badge["badge"], badge["badge"])
		revoked = mcp_tools.revoke_badge_assignment(badge=badge["badge"], member=self.student.name)
		self.assertEqual(len(revoked["revoked"]), 1)
		self.assertEqual(mcp_tools.list_badge_assignments(badge=badge["badge"])["count"], 0)

		# Coupon validation + creation
		with self.assertRaises(frappe.ValidationError):
			mcp_tools.upsert_coupon(
				code="BAD150",
				discount_type="Percentage",
				percentage_discount=150,
				applicable_items=[{"reference_doctype": "LMS Course", "reference_name": c_name}],
			)
		coupon = mcp_tools.upsert_coupon(
			code=" save20 ",
			discount_type="Percentage",
			percentage_discount=20,
			expires_on=add_days(nowdate(), 30),
			usage_limit=50,
			applicable_items=[{"reference_doctype": "LMS Course", "reference_name": c_name}],
		)
		self.cleanup_items.append(("LMS Coupon", coupon["coupon"]))
		self.assertEqual(coupon["code"], "SAVE20")

		# Student creation + enrollment across course, batch, program
		enroll_res = mcp_tools.enroll_students(
			students=[{"email": "new.learner@example.com", "first_name": "New", "last_name": "Learner"}],
			courses=[c_name],
			batches=[batch["batch"]],
			programs=[prog["program"]],
		)
		self.cleanup_items.append(("User", "new.learner@example.com"))
		for enr in frappe.get_all("LMS Enrollment", {"member": "new.learner@example.com"}, pluck="name"):
			self.cleanup_items.append(("LMS Enrollment", enr))
		for benr in frappe.get_all(
			"LMS Batch Enrollment", {"member": "new.learner@example.com"}, pluck="name"
		):
			self.cleanup_items.append(("LMS Batch Enrollment", benr))

		self.assertEqual(enroll_res["created_users"], ["new.learner@example.com"])
		self.assertTrue(
			frappe.db.exists("LMS Enrollment", {"course": c_name, "member": "new.learner@example.com"})
		)
		self.assertTrue(
			frappe.db.exists(
				"LMS Batch Enrollment", {"batch": batch["batch"], "member": "new.learner@example.com"}
			)
		)

		# Certificate issuance
		cert = mcp_tools.issue_certificate(member="new.learner@example.com", course=c_name)
		self.cleanup_items.append(("LMS Certificate", cert["certificate"]))
		if cert.get("evaluator"):
			self.cleanup_items.append(("Course Evaluator", cert["evaluator"]))

		# Meta tags
		meta_res = mcp_tools.upsert_meta_tags(
			meta_type="courses",
			route=c_name,
			meta_tags={"description": "<b>SEO Description</b>", "og:title": "MCP Course"},
		)
		self.cleanup_items.append(("Website Route Meta", meta_res["route"]))
		self.assertEqual(meta_res["meta_tags"][0]["value"], "SEO Description")

	def test_csv_imports_arabic_headers_dry_run_and_atomic_rollback(self):
		mcp_tools.update_lms_config(enable_currencies=["LYD"])
		templates = mcp_tools.get_csv_templates()
		self.assertIn("courses", templates)
		self.assertIn("students", templates)

		arabic_course_csv = (
			"\ufeff"
			'"اللقب","فئة","نشرت","دورة تدريبية مدفوعة","كمية","العملة","مقدمة قصيرة"\n'
			'"دورة التحليل المالي CSV","Accounting",1,1,750,"LYD","مقدمة الدورة"\n'
		)
		dry = mcp_tools.import_courses_csv(arabic_course_csv, dry_run=1)
		self.assertTrue(dry["dry_run"])
		self.assertFalse(dry["committed"])
		self.assertEqual(dry["processed"], 1)
		self.assertFalse(frappe.db.exists("LMS Course", {"title": "دورة التحليل المالي CSV"}))

		real = mcp_tools.import_courses_csv(arabic_course_csv, dry_run=0)
		self.assertTrue(real["committed"])
		c_name = real["results"][0]["course"]
		self.cleanup_items.append(("LMS Course", c_name))
		self.assertEqual(frappe.db.get_value("LMS Course", c_name, "course_price"), 750)

		# Atomic rollback check when second row fails validation (paid course missing currency/price)
		mixed_csv = (
			"title,published,paid_course,course_price,currency\n"
			"CSV Good Course,1,0,0,\n"
			"CSV Bad Paid Course,1,1,0,\n"
		)
		failed_imp = mcp_tools.import_courses_csv(mixed_csv, dry_run=0, atomic=1)
		self.assertFalse(failed_imp["committed"])
		self.assertEqual(failed_imp["failed"], 1)
		self.assertFalse(frappe.db.exists("LMS Course", {"title": "CSV Good Course"}))

		# Arabic Batch CSV
		start = nowdate()
		end = add_days(start, 10)
		arabic_batch_csv = (
			'"اللقب","تاريخ البدء","نهاية التاريخ","بداية الوقت","وقت الانتهاء","المنطقة الزمنية","عدد المقاعد","المقرر التعليمي (الدورات التدريبية)"\n'
			f'"دفعة CSV","{start}","{end}","16:00:00","18:00:00","Africa/Tripoli",20,"{c_name}"\n'
		)
		b_imp = mcp_tools.import_batches_csv(arabic_batch_csv, dry_run=0)
		self.assertTrue(b_imp["committed"])
		b_name = b_imp["results"][0]["batch"]
		self.cleanup_items.append(("LMS Batch", b_name))
		ar_only_batch_csv = (
			'"اللقب","تاريخ البدء","نهاية التاريخ","بداية الوقت","وقت الانتهاء","المنطقة الزمنية"\n'
			f'"دفعة المحاسبة الأولى","{start}","{end}","16:00:00","18:00:00","Africa/Tripoli"\n'
		)
		ar_b_imp = mcp_tools.import_batches_csv(ar_only_batch_csv, dry_run=0)
		self.assertTrue(ar_b_imp["committed"])
		ar_b_name = ar_b_imp["results"][0]["batch"]
		self.cleanup_items.append(("LMS Batch", ar_b_name))
		self.assertTrue(ar_b_name.startswith("batch-"))

		# Student CSV enrollment
		student_csv = (
			"email,first_name,last_name,language,courses,batches\n"
			f"csv.student@example.com,Ali,Omar,ar,{c_name},{b_name}\n"
		)
		s_imp = mcp_tools.import_students_csv(student_csv, dry_run=0)
		self.cleanup_items.append(("User", "csv.student@example.com"))
		for enr in frappe.get_all("LMS Enrollment", {"member": "csv.student@example.com"}, pluck="name"):
			self.cleanup_items.append(("LMS Enrollment", enr))
		for benr in frappe.get_all(
			"LMS Batch Enrollment", {"member": "csv.student@example.com"}, pluck="name"
		):
			self.cleanup_items.append(("LMS Batch Enrollment", benr))
		self.assertTrue(s_imp["committed"])
		self.assertTrue(
			frappe.db.exists("LMS Enrollment", {"course": c_name, "member": "csv.student@example.com"})
		)

	def test_frappe_mcp_endpoint_skills_and_call_method_integration(self):
		prev_enable_mcp = frappe.get_system_settings("enable_mcp")
		frappe.db.set_single_value("System Settings", "enable_mcp", 1)
		keys = generate_keys(self.moderator.name)
		auth_header = f"token {keys['api_key']}:{keys['api_secret']}"
		frappe.db.commit()  # nosemgrep

		def mcp_post(payload):
			return make_request(
				get_test_client(use_cookies=False).open,
				args=(),
				kwargs={
					"path": "/api/v2/mcp",
					"method": "POST",
					"headers": {
						"Content-Type": "application/json",
						"Accept": "application/json",
						"Authorization": auth_header,
						"MCP-Protocol-Version": protocol.LATEST_VERSION,
						"Mcp-Method": payload["method"],
						**(
							{"Mcp-Name": payload["params"]["name"]}
							if payload["method"] == "tools/call"
							else (
								{"Mcp-Name": payload["params"]["uri"]}
								if payload["method"] == "resources/read"
								else {}
							)
						),
					},
					"data": json.dumps(payload),
				},
				site=frappe.local.site,
			)

		try:
			skills_resp = mcp_post(
				{
					"jsonrpc": "2.0",
					"id": 1,
					"method": "skills/list",
					"params": {
						"_meta": {
							protocol.META_VERSION: protocol.LATEST_VERSION,
							protocol.META_CAPABILITIES: {},
						}
					},
				}
			)
			self.assertEqual(skills_resp.status_code, 200)
			uris = [s["uri"] for s in skills_resp.json["result"]["skills"]]
			self.assertIn("skill://lms/lms-assistant/SKILL.md", uris)

			ref_resp = mcp_post(
				{
					"jsonrpc": "2.0",
					"id": 2,
					"method": "resources/read",
					"params": {
						"uri": "skill://lms/lms-assistant/REFERENCE.md",
						"_meta": {
							protocol.META_VERSION: protocol.LATEST_VERSION,
							protocol.META_CAPABILITIES: {},
						},
					},
				}
			)
			self.assertEqual(ref_resp.status_code, 200)
			self.assertIn("lms.lms.mcp_tools", ref_resp.json["result"]["contents"][0]["text"])

			call_resp = mcp_post(
				{
					"jsonrpc": "2.0",
					"id": 3,
					"method": "tools/call",
					"params": {
						"name": "call_method",
						"arguments": {
							"method": "lms.lms.mcp_tools.upsert_course",
							"args": {
								"title": "MCP Wire E2E Course",
								"published": 1,
								"chapters": [
									{
										"title": "Wire Chapter",
										"lessons": [{"title": "Wire Lesson", "content": "Works over MCP"}],
									}
								],
							},
						},
						"_meta": {
							protocol.META_VERSION: protocol.LATEST_VERSION,
							protocol.META_CAPABILITIES: {},
						},
					},
				}
			)
			self.assertEqual(call_resp.status_code, 200)
			self.assertFalse(call_resp.json["result"]["isError"], call_resp.json["result"])
			created = call_resp.json["result"]["structuredContent"]["result"]
			self.cleanup_items.append(("LMS Course", created["course"]))
			for ch in created["upserted_chapters"]:
				for ls in ch["lessons"]:
					self.cleanup_items.append(("Course Lesson", ls["lesson"]))
				self.cleanup_items.append(("Course Chapter", ch["chapter"]))
			self.assertEqual(created["chapters_count"], 1)
		finally:
			frappe.db.set_single_value("System Settings", "enable_mcp", prev_enable_mcp)
			frappe.db.commit()  # nosemgrep
