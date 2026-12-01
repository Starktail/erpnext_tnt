import frappe
from frappe.tests import IntegrationTestCase
from requests.auth import HTTPBasicAuth

from erpnext_tnt.tests.factories import setup_tnt_settings
from erpnext_tnt.tests.fake_tnt import FakeTNT
from erpnext_tnt.tnt.tnt_api import TNTAPI


class TNTTestCase(IntegrationTestCase):
	"""Runs each test with known TNT Settings and every TNT request answered by FakeTNT."""

	def setUp(self):
		super().setUp()
		frappe.cache.delete_keys("tnt_express_town|")
		setup_tnt_settings()
		self.tnt = FakeTNT()
		self.enterContext(self.tnt.patch())

	def make_api(self, access_code: str | None = None) -> TNTAPI:
		auth = HTTPBasicAuth("tnt-user", "tnt-password")
		return TNTAPI(dt="TNT Shipment", dn="TNT-TEST", auth=auth, access_code=access_code)

	def assertResultError(self, result, error_class: type[Exception]):
		self.assertIsInstance(result.error, error_class)
		self.assertIsNone(result.data)
