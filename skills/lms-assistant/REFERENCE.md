# `lms.lms.mcp_tools` Reference (`call_method`)

All methods live under `lms.lms.mcp_tools.<method_name>` and require a Desk User (`System User`) token with appropriate LMS staff roles (`System Manager`, `Moderator`, `Course Creator`, `Batch Evaluator`).

## 1. Curriculum Authoring
- `lms.lms.mcp_tools.get_course_curriculum(course)`
- `lms.lms.mcp_tools.upsert_course(title, name=None, category=None, tags=None, short_introduction=None, description=None, image=None, video_link=None, published=None, featured=None, upcoming=None, disable_self_learning=None, paid_course=None, paid_certificate=None, enable_certification=None, course_price=None, currency=None, evaluator=None, timezone=None, instructors=None, related_courses=None, chapters=None, replace_chapters=0)`
- `lms.lms.mcp_tools.upsert_chapter_lessons(course, chapter_title, lessons=None, chapter_name=None, is_scorm_package=0, replace_lessons=0)`
- `lms.lms.mcp_tools.upsert_lesson(course, chapter, title, name=None, content=None, blocks=None, body=None, youtube=None, quiz_id=None, assignment=None, include_in_preview=None, instructor_notes=None, instructor_content=None)`
- `lms.lms.mcp_tools.reorder_curriculum(course, chapter_order=None, lesson_orders=None)`

## 2. Programs, Batches & Live Classes
- `lms.lms.mcp_tools.upsert_program(title, published=None, enforce_course_order=None, courses=None, members=None, replace_courses=0, name=None)`
- `lms.lms.mcp_tools.list_programs(published=None, limit=50)`
- `lms.lms.mcp_tools.upsert_batch(title, start_date=None, end_date=None, start_time=None, end_time=None, timezone=None, seat_count=None, allow_self_enrollment=None, published=None, category=None, medium=None, conferencing_provider=None, description=None, batch_details=None, meta_image=None, video_link=None, paid_batch=None, amount=None, amount_usd=None, currency=None, evaluation_end_date=None, courses=None, instructors=None, assessments=None, timetable=None, replace_courses=0, slug=None, name=None)`
- `lms.lms.mcp_tools.list_batches(published=None, limit=50)`
- `lms.lms.mcp_tools.upsert_live_class(title, date, time, duration, timezone, host, batch_name=None, description=None, start_url=None, join_url=None, conferencing_provider=None, google_meet_account=None, zoom_account=None, create_calendar_event=1, name=None)`
- `lms.lms.mcp_tools.list_live_class_attendance(live_class)`
- `lms.lms.mcp_tools.record_live_class_attendance(live_class, attendees, replace=0)`

## 3. Quizzes, Homeworks, Exercises, Badges & Certificates
- `lms.lms.mcp_tools.upsert_quiz(title, questions=None, course=None, lesson=None, passing_percentage=70, max_attempts=0, duration=None, show_answers=1, show_submission_history=1, shuffle_questions=0, limit_questions_to=0, enable_negative_marking=0, marks_to_cut=0, attach_to_lesson=1, replace_questions=0, name=None)`
  - Each `questions` entry accepts `{question, type: "Choices"|"User Input"|"Open Ended", marks, options: [{text, is_correct, explanation}], possibilities: [...]}`.
- `lms.lms.mcp_tools.upsert_assignment(title, question, type="Text", course=None, lesson=None, grade_assignment=0, show_answer=0, answer=None, attach_to_lesson=1, name=None)`
- `lms.lms.mcp_tools.list_assignment_submissions(assignment=None, course=None, member=None, status=None, limit=100)`
- `lms.lms.mcp_tools.grade_assignment_submission(submission, status, comments=None)`
- `lms.lms.mcp_tools.upsert_programming_exercise(title, problem_statement, language="Python", test_cases=None, name=None)`
- `lms.lms.mcp_tools.list_badges(enabled=None, event=None, reference_doctype=None)`
- `lms.lms.mcp_tools.upsert_badge(title, description=None, image=None, reference_doctype="LMS Course", event="Manual Assignment", user_field="owner", condition=None, field_to_check=None, grant_only_once=1, enabled=1, name=None)`
- `lms.lms.mcp_tools.rename_badge(old_name, new_title, description=None, condition=None)`
- `lms.lms.mcp_tools.delete_badge(badge)`
- `lms.lms.mcp_tools.award_badge(badge, members)`
- `lms.lms.mcp_tools.evaluate_badge(badge)`
- `lms.lms.mcp_tools.list_badge_assignments(badge=None, member=None, limit=100)`
- `lms.lms.mcp_tools.revoke_badge_assignment(assignment=None, badge=None, member=None)`
- `lms.lms.mcp_tools.list_certificate_templates(include_disabled=0)`
- `lms.lms.mcp_tools.upsert_certificate_template(name, html, css=None, default_print_language="ar", disabled=0)`
- `lms.lms.mcp_tools.issue_certificate(member, issue_date=None, template=None, course=None, batch_name=None, expiry_date=None, published=1)`
- `lms.lms.mcp_tools.list_certificates(member=None, course=None, batch_name=None, published=None, limit=100)`
- `lms.lms.mcp_tools.revoke_certificate(certificate)`
- `lms.lms.mcp_tools.export_certificate_pdf(certificate, template=None, color_space="CMYK", language=None)`

## 4. Coupons, Students, Media, CSVs, SEO & Config
- `lms.lms.mcp_tools.upsert_coupon(code, discount_type="Percentage", percentage_discount=0, fixed_amount_discount=0, applicable_items=None, expires_on=None, usage_limit=0, enabled=1, name=None)`
- `lms.lms.mcp_tools.enroll_students(students, courses=None, batches=None, programs=None, create_missing_users=1, send_welcome_email=0)`
- `lms.lms.mcp_tools.upload_lms_media(filename, content_base64=None, source_url=None, is_private=0, attached_to_doctype=None, attached_to_name=None, attached_to_field=None, set_on_field=0)`
- `lms.lms.mcp_tools.import_courses_csv(csv_text, dry_run=0, atomic=1)`
- `lms.lms.mcp_tools.import_batches_csv(csv_text, dry_run=0, atomic=1)`
- `lms.lms.mcp_tools.import_students_csv(csv_text, create_missing_users=1, send_welcome_email=0, dry_run=0, atomic=1)`
- `lms.lms.mcp_tools.upsert_meta_tags(meta_type, route, meta_tags)`
- `lms.lms.mcp_tools.update_lms_config(lms_settings=None, website_settings=None, system_settings=None, enable_currencies=None)`
- `lms.lms.mcp_tools.export_import_template(doctype="LMS Course", file_type="XLSX", export_records="blank_template", with_hints=1)`
