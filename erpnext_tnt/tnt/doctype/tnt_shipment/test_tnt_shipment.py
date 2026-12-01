# Copyright (c) 2025, Finfoot Tech (Pty) Ltd and Contributors
# See license.txt

import json

import frappe

from erpnext_tnt.tests.factories import RECEIVER, ShipmentFactory
from erpnext_tnt.tests.fake_tnt import ACCESS_CODE, read_fixture
from erpnext_tnt.tests.tnt_test_case import TNTTestCase
from erpnext_tnt.tnt.doctype.tnt_shipment.tnt_shipment import (
	TNT_SERVICES,
	book_tnt_shipment,
	create_tnt_shipment_doc_and_request_rates,
	get_label_data,
)
from erpnext_tnt.tnt.tasks import update_tnt_tracking

IGNORE_TEST_RECORD_DEPENDENCIES = ["Shipment"]

CONSIGNMENT_NUMBER = "GE000003143GB"
TRACKING_NUMBER = "000003143"
LABEL_FIELDS = ("label_data", "connote_data", "manifest_data", "routing_label_data")
PRINT_FORMATS = {
	"TNT Address Label": CONSIGNMENT_NUMBER,
	"TNT Consignment Note": CONSIGNMENT_NUMBER,
	"TNT Manifest": CONSIGNMENT_NUMBER,
	"TNT Routing Label": "123456782",
}


class TNTShipmentTestCase(TNTTestCase):
	def setUp(self):
		super().setUp()
		self.shipments = ShipmentFactory()

	def book(self, shipment):
		rates = create_tnt_shipment_doc_and_request_rates(shipment.name)
		service = json.dumps({"product": {"id": rates["default_service"]}})
		book_tnt_shipment(rates["tnt_shipment"], service)
		return frappe.get_doc("TNT Shipment", rates["tnt_shipment"])

	def ship_xml(self) -> str:
		return self.tnt.payloads("SHIP")[0]


class TestTNTShipmentRates(TNTShipmentTestCase):
	def test_returns_rates_with_tnt_shipment_and_default_service(self):
		shipment = self.shipments.make()

		rates = create_tnt_shipment_doc_and_request_rates(shipment.name)

		self.assertEqual(
			frappe.db.get_value("TNT Shipment", rates["tnt_shipment"], "shipment"), shipment.name
		)
		self.assertEqual(rates["default_service"], "15N")
		self.assertFalse(rates["is_hazardous"])
		self.assertEqual([rate["product"]["id"] for rate in rates["rates"]], ["15N", "12N"])

	def test_hazardous_shipment_returns_standard_services(self):
		shipment = self.shipments.make(hazardous=True)

		rates = create_tnt_shipment_doc_and_request_rates(shipment.name)

		self.assertTrue(rates["is_hazardous"])
		self.assertEqual(
			[(rate["product"]["id"], rate["product"]["productDesc"]) for rate in rates["rates"]], TNT_SERVICES
		)
		self.assertEqual(self.tnt.payloads("PRICE"), [])


class TestTNTShipmentBooking(TNTShipmentTestCase):
	def test_stores_consignment_and_label_data(self):
		tnt_shipment = self.book(self.shipments.make())

		self.assertEqual(tnt_shipment.status, "Created")
		self.assertEqual(
			(tnt_shipment.tnt_shipment_id, tnt_shipment.tracking_number, tnt_shipment.access_code),
			(CONSIGNMENT_NUMBER, TRACKING_NUMBER, ACCESS_CODE),
		)
		for field in LABEL_FIELDS:
			with self.subTest(field=field):
				self.assertTrue(get_label_data(tnt_shipment.name, field))

	def test_updates_shipment(self):
		shipment = self.shipments.make()

		self.book(shipment)

		shipment.reload()
		self.assertEqual((shipment.shipment_id, shipment.carrier), (TRACKING_NUMBER, "TNT Express"))

	def test_ship_xml_contains_account_receiver_and_hazardous_flag(self):
		self.book(self.shipments.make())

		self.assertIn("<ACCOUNT><![CDATA[000123456]]></ACCOUNT>", self.ship_xml())
		self.assertIn("<COMPANYNAME><![CDATA[TNT Test Customer]]></COMPANYNAME>", self.ship_xml())
		self.assertIn("<HAZARDOUS><![CDATA[N]]></HAZARDOUS>", self.ship_xml())

	def test_ship_xml_uses_address_title_as_receiver(self):
		self.book(self.shipments.make(custom_tnt_use_address_title_as_receiver=1))
		self.assertIn(f"<COMPANYNAME><![CDATA[{RECEIVER}]]></COMPANYNAME>", self.ship_xml())

	def test_hazardous_ship_xml(self):
		self.book(self.shipments.make(hazardous=True))

		self.assertIn("<HAZARDOUS><![CDATA[Y]]></HAZARDOUS>", self.ship_xml())
		self.assertIn("<UNNUMBER><![CDATA[3480]]></UNNUMBER>", self.ship_xml())

	def test_label_print_formats_render(self):
		tnt_shipment = self.book(self.shipments.make())

		for print_format, expected in PRINT_FORMATS.items():
			with self.subTest(print_format=print_format):
				html = frappe.get_print("TNT Shipment", tnt_shipment.name, print_format=print_format)
				self.assertIn(expected, html)

	def test_get_label_data_rejects_unknown_field(self):
		self.assertRaises(ValueError, get_label_data, "TNT-TEST", "error")


class TestTNTShipmentTracking(TNTShipmentTestCase):
	def setUp(self):
		super().setUp()
		self.shipment = self.shipments.make()
		self.tnt_shipment = self.book(self.shipment)

	def test_fetch_tracking_returns_tracking_info(self):
		tracking = self.tnt_shipment.fetch_tracking_tnt_express_api()

		self.assertEqual(
			tracking,
			{
				"awb_number": TRACKING_NUMBER,
				"tracking_status": "Delivered",
				"tracking_status_info": "20261203",
				"tracking_url": None,
			},
		)
		self.assertIn(
			f"<ConsignmentNumber>{TRACKING_NUMBER}</ConsignmentNumber>", self.tnt.payloads("TRACK")[0]
		)

	def test_fetch_tracking_sets_status_from_summary_code(self):
		for summary_code, status in (("EXC", "Exception"), ("INT", "In Transit"), ("DEL", "Delivered")):
			with self.subTest(summary_code=summary_code):
				self.tnt.respond("TRACK", read_fixture("tracking.xml").replace(">DEL<", f">{summary_code}<"))
				self.tnt_shipment.fetch_tracking_tnt_express_api()
				self.assertEqual(
					frappe.db.get_value("TNT Shipment", self.tnt_shipment.name, "status"), status
				)

	def test_update_tnt_tracking_sets_shipment_tracking_fields(self):
		update_tnt_tracking(self.shipment.name, TRACKING_NUMBER)

		self.shipment.reload()
		self.assertEqual(
			(self.shipment.awb_number, self.shipment.tracking_status, self.shipment.tracking_status_info),
			(TRACKING_NUMBER, "Delivered", "20261203"),
		)
		self.assertEqual(frappe.db.get_value("TNT Shipment", self.tnt_shipment.name, "status"), "Delivered")

	def test_update_tnt_tracking_ignores_unknown_tracking_number(self):
		self.assertIsNone(update_tnt_tracking(self.shipment.name, "999999999"))
		self.assertEqual(self.tnt.payloads("TRACK"), [])
