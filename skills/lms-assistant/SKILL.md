---
name: lms-assistant
description: Manage Frappe LMS courses, chapters, lessons, batches, programs, quizzes, assignments, badges, coupons, students, media uploads, CSV imports, and SEO meta tags safely over /api/v2/mcp.
---

# Frappe LMS Assistant Skill (`/api/v2/mcp`)

Use this skill whenever managing or updating Frappe LMS data through the site's built-in `/api/v2/mcp` endpoint (`call_method` + document tools).

## Core Safety Rules

1. **Never overwrite LMS curriculum child tables directly via `update_document`:**
   - `update_document` replaces entire child tables (`LMS Course.chapters`, `Course Chapter.lessons`, `LMS Program.program_courses`, `LMS Quiz.questions`), which deletes omitted rows and can leave dangling references.
   - Always call the atomic methods in `lms.lms.mcp_tools.*` via `call_method`.
2. **Start every session with `lms.lms.mcp_tools.get_lms_admin_overview`:**
   - Inspect existing courses, counts, enabled currencies, and `integrity` (`broken_chapter_refs`, `broken_lesson_refs`, `orphan_chapters`, `orphan_lessons`) before mutating data.
3. **Preview CSVs with `dry_run=1` first:**
   - Call `import_courses_csv`, `import_batches_csv`, or `import_students_csv` with `dry_run=1` to validate every row before committing with `dry_run=0`.
4. **Upload media via `lms.lms.mcp_tools.upload_lms_media`:**
   - Because `/api/v2/mcp` only accepts JSON-RPC (`application/json`), pass `content_base64` or a public `https://` `source_url` to `upload_lms_media` (with `set_on_field=1` to attach directly to `LMS Course.image`, `LMS Badge.image`, `LMS Batch.meta_image`, or `Website Settings.app_logo`).

## Method Index (`lms.lms.mcp_tools.*` via `call_method`)

See `skill://lms/lms-assistant/REFERENCE.md` for full parameters and examples:
- **Audit & Overview:** `get_lms_admin_overview`, `get_course_curriculum`, `get_csv_templates`
- **Media Upload:** `upload_lms_media`
- **Curriculum:** `upsert_course`, `upsert_chapter_lessons`, `upsert_lesson`, `reorder_curriculum`
- **Programs & Batches:** `upsert_program`, `upsert_batch`, `upsert_live_class`
- **Assessments & Credentials:** `upsert_quiz`, `upsert_assignment`, `list_assignment_submissions`, `grade_assignment_submission`, `upsert_programming_exercise`, `list_badges`, `upsert_badge`, `award_badge`, `evaluate_badge`, `list_badge_assignments`, `revoke_badge_assignment`, `list_certificate_templates`, `upsert_certificate_template`, `issue_certificate`, `list_certificates`, `revoke_certificate`, `export_certificate_pdf`
- **Commerce & Students:** `upsert_coupon`, `enroll_students`
- **CSV Imports:** `import_courses_csv`, `import_batches_csv`, `import_students_csv`
- **SEO & Site Settings:** `upsert_meta_tags`, `update_lms_config`
