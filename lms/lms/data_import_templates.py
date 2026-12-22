# Copyright (c) 2026, SWE Pioneers and contributors
# For license information, please see license.txt

"""Enhanced Data Import template downloads with field types, options, hints, XLSX & ODS."""

from __future__ import annotations

import csv
import io
import zipfile
from xml.sax.saxutils import escape

import frappe
from frappe import _
from frappe.core.doctype.data_import.exporter import Exporter
from frappe.model.utils.user_settings import get_user_settings


def _get_field_hint(df, child_label: str | None = None) -> dict:
	"""Return structured type, required flag, allowed options, and example for a DocField."""
	ft = df.fieldtype
	reqd = bool(df.reqd)
	options_list: list[str] = []
	hint = ft
	example = ""

	if ft == "Select":
		options_list = [o.strip() for o in (df.options or "").split("\n") if o.strip()]
		hint = f"Select: {' | '.join(options_list)}" if options_list else "Select"
		example = options_list[0] if options_list else ""
	elif ft == "Check":
		options_list = ["0", "1"]
		hint = "Check: 0 | 1"
		example = "1"
	elif ft == "Link":
		target = df.options or ""
		if target and frappe.db.exists("DocType", target):
			try:
				count = frappe.db.count(target)
				if count <= 30:
					options_list = frappe.get_all(target, pluck="name", order_by="name asc", limit_page_length=30)
			except Exception:
				options_list = []
		if options_list:
			hint = f"Link ({target}): {' | '.join(options_list[:12])}" + (" ..." if len(options_list) > 12 else "")
			example = options_list[0]
		else:
			hint = f"Link -> {target}"
			example = f"<{target}>"
	elif ft == "Date":
		hint = "Date (YYYY-MM-DD)"
		example = frappe.utils.today()
	elif ft == "Time":
		hint = "Time (HH:MM:SS)"
		example = "19:00:00"
	elif ft == "Datetime":
		hint = "Datetime (YYYY-MM-DD HH:MM:SS)"
		example = f"{frappe.utils.today()} 19:00:00"
	elif ft in ("Int", "Float", "Currency"):
		hint = f"{ft} (number)"
		example = "100" if ft == "Currency" else "1"
	elif ft in ("Attach", "Attach Image"):
		hint = f"{ft} (/files/...)"
		example = "/files/image.jpg"
	elif ft == "Text Editor":
		hint = "HTML / Rich Text"
		example = "<p>...</p>"
	else:
		hint = ft
		example = ""

	label = _(df.label or df.fieldname)
	if child_label:
		label = f"{label} ({child_label})"

	return {
		"fieldname": df.fieldname,
		"label": label,
		"fieldtype": ft,
		"required": "Yes" if reqd else "No",
		"options_list": options_list,
		"hint": f"{'[Required] ' if reqd else ''}{hint}",
		"example": example,
	}


def _collect_template_columns(doctype: str, export_fields: dict | None = None) -> tuple[list[str], list[dict]]:
	"""Return (header_labels, column_metadata_list) matching Frappe Exporter columns."""
	meta = frappe.get_meta(doctype)
	selected_parent = (export_fields or {}).get(doctype)

	headers: list[str] = [_("ID")]
	col_meta: list[dict] = [
		{
			"fieldname": "name",
			"label": _("ID"),
			"fieldtype": "ID",
			"required": "No",
			"options_list": [],
			"hint": "ID (leave blank for new, or existing ID to update)",
			"example": "",
		}
	]

	skip_types = {"Section Break", "Column Break", "Tab Break", "HTML", "Button", "Fold"}
	for df in meta.fields:
		if df.fieldtype in skip_types:
			continue
		if df.fieldtype in ("Table", "Table MultiSelect"):
			child_dt = df.options
			if not child_dt or not frappe.db.exists("DocType", child_dt):
				continue
			child_meta = frappe.get_meta(child_dt)
			child_label = _(df.label or df.fieldname)
			selected_child = (export_fields or {}).get(df.fieldname)
			if selected_parent is not None and not selected_child:
				continue
			headers.append(f"{_('ID')} ({child_label})")
			col_meta.append(
				{
					"fieldname": f"{df.fieldname}.name",
					"label": f"{_('ID')} ({child_label})",
					"fieldtype": "ID",
					"required": "No",
					"options_list": [],
					"hint": f"Child Row ID ({child_label}) - leave blank for new",
					"example": "",
				}
			)
			for cdf in child_meta.fields:
				if cdf.fieldtype in skip_types:
					continue
				if selected_child and cdf.fieldname not in selected_child:
					continue
				if not selected_child and not cdf.reqd and df.fieldtype == "Table MultiSelect":
					continue
				info = _get_field_hint(cdf, child_label=child_label)
				headers.append(info["label"])
				col_meta.append(info)
		else:
			if selected_parent is not None and df.fieldname not in selected_parent:
				continue
			info = _get_field_hint(df)
			headers.append(info["label"])
			col_meta.append(info)

	return headers, col_meta


def _build_xlsx_bytes(doctype: str, headers: list[str], col_meta: list[dict], rows: list[list]) -> bytes:
	import openpyxl
	from openpyxl.comments import Comment
	from openpyxl.styles import Alignment, Font, PatternFill
	from openpyxl.utils import get_column_letter
	from openpyxl.worksheet.datavalidation import DataValidation

	wb = openpyxl.Workbook()
	ws = wb.active
	ws.title = "Template"

	header_fill = PatternFill(start_color="1F2937", end_color="1F2937", fill_type="solid")
	header_font = Font(bold=True, color="FFFFFF")
	hint_fill = PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid")
	hint_font = Font(italic=True, color="475569", size=9)

	ws.append(headers)
	for idx, cell in enumerate(ws[1], start=1):
		cell.fill = header_fill
		cell.font = header_font
		cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
		meta_item = col_meta[idx - 1]
		cell.comment = Comment(meta_item["hint"], "LMS Template")
		ws.column_dimensions[get_column_letter(idx)].width = max(18, min(36, len(str(headers[idx - 1])) + 6))

	# Row 2: Hint / allowed options row
	ws.append([m["hint"] for m in col_meta])
	for cell in ws[2]:
		cell.fill = hint_fill
		cell.font = hint_font
		cell.alignment = Alignment(wrap_text=True)

	# Row 3: Example row (when no existing rows) or actual exported records
	if rows:
		for r in rows:
			ws.append(r)
	else:
		ws.append([m["example"] for m in col_meta])

	# Add Excel dropdown DataValidation for Select, Check, and small Link fields
	for idx, m in enumerate(col_meta, start=1):
		opts = m.get("options_list") or []
		if opts and len(",".join(opts)) < 240:
			col_letter = get_column_letter(idx)
			dv = DataValidation(type="list", formula1=f'"{",".join(opts)}"', allow_blank=True)
			ws.add_data_validation(dv)
			dv.add(f"{col_letter}3:{col_letter}500")

	# Sheet 2: Field Guide
	guide = wb.create_sheet(title="Field Guide")
	guide.append(["Column Header", "Fieldname", "Type", "Required", "Allowed Options / Hint", "Example"])
	for cell in guide[1]:
		cell.fill = header_fill
		cell.font = header_font
	for m in col_meta:
		guide.append([m["label"], m["fieldname"], m["fieldtype"], m["required"], m["hint"], m["example"]])
	for col_idx, width in enumerate([28, 24, 16, 12, 52, 24], start=1):
		guide.column_dimensions[get_column_letter(col_idx)].width = width

	buf = io.BytesIO()
	wb.save(buf)
	return buf.getvalue()


def _ods_row_xml(values: list) -> str:
	cells = []
	for v in values:
		text = escape("" if v is None else str(v))
		cells.append(f'<table:table-cell office:value-type="string"><text:p>{text}</text:p></table:table-cell>')
	return f"<table:table-row>{''.join(cells)}</table:table-row>"


def _build_ods_bytes(headers: list[str], col_meta: list[dict], rows: list[list]) -> bytes:
	template_rows = [_ods_row_xml(headers), _ods_row_xml([m["hint"] for m in col_meta])]
	if rows:
		for r in rows:
			template_rows.append(_ods_row_xml(r))
	else:
		template_rows.append(_ods_row_xml([m["example"] for m in col_meta]))

	guide_rows = [
		_ods_row_xml(["Column Header", "Fieldname", "Type", "Required", "Allowed Options / Hint", "Example"])
	]
	for m in col_meta:
		guide_rows.append(_ods_row_xml([m["label"], m["fieldname"], m["fieldtype"], m["required"], m["hint"], m["example"]]))

	content_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<office:document-content
  xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"
  xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0"
  xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"
  office:version="1.2">
  <office:body>
    <office:spreadsheet>
      <table:table table:name="Template">
        {''.join(template_rows)}
      </table:table>
      <table:table table:name="Field Guide">
        {''.join(guide_rows)}
      </table:table>
    </office:spreadsheet>
  </office:body>
</office:document-content>"""

	manifest_xml = """<?xml version="1.0" encoding="UTF-8"?>
<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0" manifest:version="1.2">
  <manifest:file-entry manifest:full-path="/" manifest:media-type="application/vnd.oasis.opendocument.spreadsheet"/>
  <manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/>
</manifest:manifest>"""

	buf = io.BytesIO()
	with zipfile.ZipFile(buf, "w") as zf:
		zf.writestr("mimetype", "application/vnd.oasis.opendocument.spreadsheet", compress_type=zipfile.ZIP_STORED)
		zf.writestr("META-INF/manifest.xml", manifest_xml, compress_type=zipfile.ZIP_DEFLATED)
		zf.writestr("content.xml", content_xml, compress_type=zipfile.ZIP_DEFLATED)
	return buf.getvalue()


def _build_csv_bytes(headers: list[str], col_meta: list[dict], rows: list[list]) -> bytes:
	out = io.StringIO()
	writer = csv.writer(out)
	writer.writerow(headers)
	writer.writerow([f"# {m['hint']}" for m in col_meta])
	if rows:
		for r in rows:
			writer.writerow(r)
	else:
		writer.writerow([m["example"] for m in col_meta])
	return ("\ufeff" + out.getvalue()).encode("utf-8")


@frappe.whitelist()
def download_template(
	doctype: str,
	export_fields: str | dict | None = None,
	export_records: str | None = None,
	export_filters: str | dict | list | None = None,
	file_type: str = "CSV",
	with_hints: int | bool = 1,
):
	"""Download Data Import template in CSV, Excel/XLSX, or ODS with field types, options & examples."""
	frappe.has_permission(doctype, "read", throw=True)
	export_fields = frappe.parse_json(export_fields)
	export_filters = frappe.parse_json(export_filters)
	export_data = export_records != "blank_template"
	ft_upper = (file_type or "CSV").strip().upper()

	# If standard CSV without hints is explicitly requested, delegate to Frappe Exporter
	if ft_upper == "CSV" and not frappe.utils.cint(with_hints):
		list_settings = frappe.parse_json(get_user_settings(doctype)).get("List", {})
		sort_by = list_settings.get("sort_by")
		sort_order = list_settings.get("sort_order")
		if sort_by and not frappe.get_meta(doctype).get_field(sort_by):
			sort_by = None
		if sort_order and sort_order.upper() not in ("ASC", "DESC"):
			sort_order = None
		order_by = f"{sort_by} {sort_order}" if sort_by and sort_order else None
		e = Exporter(
			doctype,
			export_fields=export_fields,
			export_data=export_data,
			export_filters=export_filters,
			file_type=file_type,
			export_page_length=5 if export_records == "5_records" else None,
			order_by=order_by,
		)
		e.build_response()
		return

	_gen_headers, col_meta = _collect_template_columns(doctype, export_fields=export_fields)
	if export_fields:
		e = Exporter(
			doctype,
			export_fields=export_fields,
			export_data=export_data,
			export_filters=export_filters,
			file_type="CSV",
			export_page_length=5 if export_records == "5_records" else None,
		)
		csv_matrix = e.get_csv_array()
		headers = csv_matrix[0] if csv_matrix else _gen_headers
		data_rows = csv_matrix[1:] if len(csv_matrix) > 1 else []
	else:
		headers = _gen_headers
		data_rows = []
		if export_data:
			parent_fields = [m["fieldname"] for m in col_meta if "." not in m["fieldname"]]
			recs = frappe.get_all(
				doctype,
				filters=export_filters or {},
				fields=parent_fields,
				limit_page_length=5 if export_records == "5_records" else 200,
			)
			for rec in recs:
				data_rows.append([rec.get(m["fieldname"], "") if "." not in m["fieldname"] else "" for m in col_meta])
	# Align col_meta length with Exporter headers (fallback by label match)
	by_label = {m["label"]: m for m in col_meta}
	aligned_meta = []
	for idx, h in enumerate(headers):
		if h in by_label:
			aligned_meta.append(by_label[h])
		elif idx < len(col_meta):
			aligned_meta.append(col_meta[idx])
		else:
			aligned_meta.append(
				{
					"fieldname": h,
					"label": h,
					"fieldtype": "Data",
					"required": "No",
					"options_list": [],
					"hint": "Data",
					"example": "",
				}
			)

	slug = frappe.scrub(doctype)
	if ft_upper in ("EXCEL", "XLSX"):
		content = _build_xlsx_bytes(doctype, headers, aligned_meta, data_rows)
		frappe.local.response.filename = f"{slug}_template.xlsx"
		frappe.local.response.filecontent = content
		frappe.local.response.type = "binary"
	elif ft_upper == "ODS":
		content = _build_ods_bytes(headers, aligned_meta, data_rows)
		frappe.local.response.filename = f"{slug}_template.ods"
		frappe.local.response.filecontent = content
		frappe.local.response.type = "binary"
	else:
		content = _build_csv_bytes(headers, aligned_meta, data_rows)
		frappe.local.response.filename = f"{slug}_template.csv"
		frappe.local.response.filecontent = content
		frappe.local.response.type = "binary"
