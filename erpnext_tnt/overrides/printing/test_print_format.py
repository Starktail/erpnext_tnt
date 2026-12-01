import json
from unittest.mock import patch

import frappe

from erpnext_tnt.overrides.printing.print_format import custom_download_pdf
from erpnext_tnt.tests.factories import ShipmentFactory, setup_tnt_settings
from erpnext_tnt.tests.tnt_test_case import TNTTestCase

PDF = b"%PDF-1.4 test"
MARGINS = {"margin-left": "0mm", "margin-right": "0mm"}
PDF_OPTIONS = {"TNT Address Label": MARGINS, "TNT Manifest": MARGINS}


class TestCustomDownloadPDF(TNTTestCase):
	def setUp(self):
		super().setUp()
		setup_tnt_settings(pdf_options=json.dumps(PDF_OPTIONS))
		self.get_print = self.enterContext(patch("frappe.get_print", return_value=PDF))

	def test_overrides_core_download_pdf(self):
		overrides = frappe.get_hooks("override_whitelisted_methods")["frappe.utils.print_format.download_pdf"]
		self.assertEqual(overrides[-1], "erpnext_tnt.overrides.printing.print_format.custom_download_pdf")

	def test_applies_tnt_pdf_options_to_tnt_print_formats(self):
		options = self.download(self.make_tnt_shipment(), "TNT Address Label")["pdf_options"]
		self.assertEqual(options, MARGINS)

	def test_tnt_print_format_without_options_gets_empty_options(self):
		options = self.download(self.make_tnt_shipment(), "TNT Routing Label")["pdf_options"]
		self.assertEqual(options, {})

	def test_ignores_tnt_pdf_options_for_other_doctypes(self):
		self.assertEqual(self.download(self.make_todo(), "TNT Address Label")["pdf_options"], {})

	def test_returns_pdf_response(self):
		todo = self.make_todo()
		custom_download_pdf(todo.doctype, todo.name)
		response = frappe.local.response
		self.assertEqual(
			(response.filename, response.filecontent, response.type), (f"{todo.name}.pdf", PDF, "pdf")
		)

	def download(self, doc, print_format: str) -> dict:
		custom_download_pdf(doc.doctype, doc.name, print_format)
		return self.get_print.call_args.kwargs

	def make_tnt_shipment(self):
		shipment = ShipmentFactory().make(submit=False)
		return frappe.get_doc({"doctype": "TNT Shipment", "shipment": shipment.name}).insert()

	def make_todo(self):
		return frappe.get_doc({"doctype": "ToDo", "description": "PDF override test"}).insert()
