import frappe
from frappe.contacts.doctype.address.address import get_address_display
from frappe.utils import add_days, today

TNT_SETTINGS = {
	"shipping_enabled": 1,
	"labels_enabled": 1,
	"live_mode": 0,
	"shipping_api_username": "tnt-shipping-user",
	"shipping_api_password": "tnt-shipping-password",
	"label_api_username": "tnt-label-user",
	"label_api_password": "tnt-label-password",
	"tnt_account": "000123456",
	"company_vat_number": "DE123456789",
	"hazardous_goods_un_number": "3480",
	"default_service_code": "15N",
	"express_connect_shipping_endpoint": "https://tnt.test/expressconnect/shipping/ship",
	"express_connect_pricing_endpoint": "https://tnt.test/expressconnect/pricing/getprice",
	"express_connect_lookup_endpoint": "https://tnt.test/expressconnect/pricing/gettownpost",
	"express_connect_tracking_endpoint": "https://tnt.test/expressconnect/track.do",
	"express_label_endpoint": "https://tnt.test/expresslabel/documentation/getlabel",
}

CUSTOMER = "TNT Test Customer"
RECEIVER = "TNT Test Receiver"
SHIPPER = "tnt.shipper@example.com"
ITEMS = {False: "TNT Test Item", True: "TNT Test Hazardous Item"}
PARCEL = {"length": 30, "width": 20, "height": 10, "weight": 2.5, "count": 1}


def setup_tnt_settings(**overrides):
	settings = frappe.get_single("TNT Settings")
	settings.update({**TNT_SETTINGS, **overrides})
	settings.save()
	return settings


def ensure(doctype: str, filters: dict, **values) -> str:
	"""Returns the record matching `filters`, inserting it with `values` when missing."""
	if name := frappe.db.exists(doctype, filters):
		return name
	return frappe.get_doc({"doctype": doctype, **filters, **values}).insert().name


class ShipmentFactory:
	"""Builds Company to Customer Shipments with everything a TNT booking reads."""

	def __init__(self):
		self.company = frappe.db.get_single_value("Global Defaults", "default_company")
		self.customer = ensure("Customer", {"customer_name": CUSTOMER}, customer_type="Company")
		self.shipper = ensure(
			"User", {"email": SHIPPER}, first_name="Tina", last_name="Shipper", phone="+49 89 1234567"
		)
		self.pickup_address = self.ensure_address(
			"TNT Test Warehouse", "Company", self.company, "Munich", "80331"
		)
		self.delivery_address = self.ensure_address(RECEIVER, "Customer", self.customer, "Berlin", "10115")
		self.delivery_contact = self.ensure_contact()

	def make(self, hazardous: bool = False, submit: bool = True, **values):
		delivery_note = self.make_delivery_note(hazardous)
		shipment = frappe.get_doc({**self.shipment_values(delivery_note, hazardous), **values})
		shipment.insert()
		if submit:
			shipment.submit()
		return shipment

	def shipment_values(self, delivery_note, hazardous: bool) -> dict:
		return {
			"doctype": "Shipment",
			"pickup_from_type": "Company",
			"pickup_company": self.company,
			"pickup_address_name": self.pickup_address,
			"pickup_address": get_address_display(self.pickup_address),
			"pickup_contact_person": self.shipper,
			"delivery_to_type": "Customer",
			"delivery_customer": self.customer,
			"delivery_address_name": self.delivery_address,
			"delivery_contact_name": self.delivery_contact,
			"pickup_date": add_days(today(), 1),
			"pickup_from": "09:00",
			"pickup_to": "17:00",
			"description_of_content": "Solar panels",
			"value_of_goods": delivery_note.grand_total,
			"custom_tnt_hazardous_weight": 1.5 if hazardous else 0,
			"shipment_parcel": [PARCEL],
			"shipment_delivery_note": [
				{"delivery_note": delivery_note.name, "grand_total": delivery_note.grand_total}
			],
		}

	def make_delivery_note(self, hazardous: bool):
		item = {"item_code": self.ensure_item(hazardous), "qty": 1, "rate": 100}
		delivery_note = frappe.get_doc(
			{"doctype": "Delivery Note", "company": self.company, "customer": self.customer, "items": [item]}
		)
		delivery_note.insert()
		delivery_note.submit()
		return delivery_note

	def ensure_item(self, hazardous: bool) -> str:
		return ensure(
			"Item",
			{"item_code": ITEMS[hazardous]},
			item_group=frappe.db.get_value("Item Group", {"is_group": 0}),
			stock_uom="Nos",
			is_stock_item=0,
			custom_tnt_is_hazardous=int(hazardous),
		)

	def ensure_address(self, title: str, link_doctype: str, link_name: str, city: str, pincode: str) -> str:
		return ensure(
			"Address",
			{"address_title": title},
			address_type="Shipping",
			address_line1="Teststrasse 1",
			city=city,
			pincode=pincode,
			country="Germany",
			links=[{"link_doctype": link_doctype, "link_name": link_name}],
		)

	def ensure_contact(self) -> str:
		return ensure(
			"Contact",
			{"first_name": "Erika", "last_name": "Mustermann"},
			email_ids=[{"email_id": "erika@example.com", "is_primary": 1}],
			phone_nos=[{"phone": "+49 30 1234567", "is_primary_phone": 1}],
			links=[{"link_doctype": "Customer", "link_name": self.customer}],
		)
