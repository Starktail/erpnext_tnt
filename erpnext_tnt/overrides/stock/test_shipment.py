import frappe
from frappe.utils import add_days, getdate, today

from erpnext_tnt.tests.factories import ShipmentFactory
from erpnext_tnt.tests.tnt_test_case import TNTTestCase


class TestCustomShipment(TNTTestCase):
	def setUp(self):
		super().setUp()
		self.shipments = ShipmentFactory()

	def test_flags_hazardous_items_from_delivery_notes(self):
		self.assertTrue(self.shipments.make(hazardous=True, submit=False).custom_tnt_is_hazardous)
		self.assertFalse(self.shipments.make(submit=False).custom_tnt_is_hazardous)

	def test_blocks_submit_without_hazardous_weight(self):
		shipment = self.shipments.make(hazardous=True, submit=False, custom_tnt_hazardous_weight=0)
		self.assertRaisesRegex(frappe.ValidationError, "Hazardous Weight can not be 0", shipment.submit)

	def test_submits_with_hazardous_weight(self):
		self.assertEqual(self.shipments.make(hazardous=True).docstatus, 1)

	def test_pickup_in_future_is_valid(self):
		self.make_pickup(days=1).validate_pickup_date_time_in_future()

	def test_pickup_in_past_throws(self):
		shipment = self.make_pickup(days=-1)
		self.assertRaisesRegex(
			frappe.ValidationError, "must be in the future", shipment.validate_pickup_date_time_in_future
		)

	def test_missing_pickup_time_throws(self):
		shipment = self.make_pickup(days=1, pickup_from=None)
		self.assertRaisesRegex(
			frappe.ValidationError, "must be set", shipment.validate_pickup_date_time_in_future
		)

	def make_pickup(self, days: int, pickup_from: str | None = "09:00"):
		shipment = frappe.new_doc("Shipment")
		shipment.pickup_date = getdate(add_days(today(), days))
		shipment.pickup_from = pickup_from
		return shipment
