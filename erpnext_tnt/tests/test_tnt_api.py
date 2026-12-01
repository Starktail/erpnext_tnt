import requests

from erpnext_tnt.exceptions import TNTAPIDisabledError, TNTAPIError, TNTAPIUnexpectedResponseError
from erpnext_tnt.tests.factories import setup_tnt_settings
from erpnext_tnt.tests.fake_tnt import ACCESS_CODE, read_fixture
from erpnext_tnt.tests.tnt_test_case import TNTTestCase

SHIP_XML = "<ESHIPPER><CONSIGNMENTBATCH>Müller &amp; Co</CONSIGNMENTBATCH></ESHIPPER>"
PRICE_XML = "<priceRequest><appId>PC</appId></priceRequest>"
CITY_XML = "<townSearchRequest><town>München</town></townSearchRequest>"


class TestTNTAPISettings(TNTTestCase):
	def test_disabled_shipping_raises(self):
		setup_tnt_settings(shipping_enabled=0)
		self.assertRaises(TNTAPIDisabledError, self.make_api)


class TestTNTAPIShipping(TNTTestCase):
	def test_returns_access_code_and_consignment_number(self):
		result = self.make_api().request_shipping(SHIP_XML)

		self.assertIsNone(result.error)
		self.assertEqual(result.data["access_code"], ACCESS_CODE)
		self.assertEqual(result.data["tnt_shipment"]["tnt_shipment_id"], "GE000003143GB")
		self.assertEqual(result.raw_response_text, read_fixture("ship_result.xml"))

	def test_posts_shipment_then_requests_result(self):
		self.make_api().request_shipping(SHIP_XML)

		self.assertEqual(self.tnt.payloads("SHIP"), [SHIP_XML])
		self.assertEqual(self.tnt.payloads("GET_RESULT"), [f"GET_RESULT:{ACCESS_CODE}"])

	def test_error_document_is_api_error(self):
		self.tnt.respond_with_fixture("GET_RESULT", "ship_error.xml")
		self.assertResultError(self.make_api().request_shipping(SHIP_XML), TNTAPIError)

	def test_runtime_error_is_api_error(self):
		self.tnt.respond_with_fixture("GET_RESULT", "runtime_error.xml")
		self.assertResultError(self.make_api().request_shipping(SHIP_XML), TNTAPIError)

	def test_unsuccessful_create_is_api_error(self):
		failed = read_fixture("ship_result.xml").replace("<SUCCESS>Y</SUCCESS>", "<SUCCESS>N</SUCCESS>", 1)
		self.tnt.respond("GET_RESULT", failed)
		self.assertResultError(self.make_api().request_shipping(SHIP_XML), TNTAPIError)

	def test_unparseable_result_is_unexpected(self):
		self.tnt.respond("GET_RESULT", "Service unavailable")
		self.assertResultError(self.make_api().request_shipping(SHIP_XML), TNTAPIUnexpectedResponseError)

	def test_xml_answer_to_shipment_post_is_unexpected(self):
		self.tnt.respond_with_fixture("SHIP", "runtime_error.xml")

		result = self.make_api().request_shipping(SHIP_XML)

		self.assertResultError(result, TNTAPIUnexpectedResponseError)
		self.assertEqual(self.tnt.payloads("GET_RESULT"), [])

	def test_http_error_on_shipment_post_is_unexpected(self):
		self.tnt.respond("SHIP", "Internal Server Error", status_code=500)
		self.assertResultError(self.make_api().request_shipping(SHIP_XML), TNTAPIUnexpectedResponseError)

	def test_missing_access_code_raises(self):
		self.tnt.respond("SHIP", "FAILED")
		self.assertRaises(TNTAPIUnexpectedResponseError, self.make_api().request_shipping, SHIP_XML)

	def test_connection_error_is_returned(self):
		error = requests.ConnectionError("TNT unreachable")
		self.tnt.raise_error("SHIP", error)
		self.assertIs(self.make_api().request_shipping(SHIP_XML).error, error)


class TestTNTAPIRates(TNTTestCase):
	def test_parses_rated_services(self):
		result = self.make_api().request_rates(PRICE_XML)
		rates = result.data["rates"]

		self.assertIsNone(result.error)
		self.assertEqual([rate["product"]["id"] for rate in rates], ["15N", "12N"])
		self.assertEqual(rates[0]["product"]["productDesc"], "Express")
		self.assertEqual(
			(rates[0]["totalPrice"], rates[0]["totalPriceExclVat"], rates[0]["vatAmount"]),
			("42.50", "35.71", "6.79"),
		)
		self.assertEqual([charge["chargeCode"] for charge in rates[0]["chargeElements"]], ["EXP", "FS"])
		self.assertEqual(rates[0]["chargeElements"][1]["chargeValue"], "5.71")

	def test_posts_raw_xml(self):
		self.make_api().request_rates(PRICE_XML)
		self.assertEqual(self.tnt.payloads("PRICE"), [PRICE_XML])

	def test_runtime_error_is_api_error(self):
		self.tnt.respond_with_fixture("PRICE", "runtime_error.xml")
		self.assertResultError(self.make_api().request_rates(PRICE_XML), TNTAPIError)

	def test_document_without_price_response_is_api_error(self):
		self.tnt.respond("PRICE", "<document><errors><error>Invalid account</error></errors></document>")
		self.assertResultError(self.make_api().request_rates(PRICE_XML), TNTAPIError)

	def test_unparseable_response_is_unexpected(self):
		self.tnt.respond("PRICE", "Service unavailable")
		self.assertResultError(self.make_api().request_rates(PRICE_XML), TNTAPIUnexpectedResponseError)

	def test_connection_error_is_returned(self):
		error = requests.Timeout("TNT timed out")
		self.tnt.raise_error("PRICE", error)
		self.assertIs(self.make_api().request_rates(PRICE_XML).error, error)


class TestTNTAPICity(TNTTestCase):
	def test_returns_first_town(self):
		result = self.make_api().validate_city(CITY_XML)

		self.assertIsNone(result.error)
		self.assertEqual(result.data, {"town": "MUENCHEN"})

	def test_posts_utf8_xml(self):
		self.make_api().validate_city(CITY_XML)
		self.assertEqual(self.tnt.payloads("CITY"), [CITY_XML])

	def test_error_document_is_api_error_with_reason(self):
		self.tnt.respond_with_fixture("CITY", "city_error.xml")

		result = self.make_api().validate_city(CITY_XML)

		self.assertResultError(result, TNTAPIError)
		self.assertEqual(str(result.error), "Town not found. NOWHERE 00000 DE")

	def test_unknown_root_is_api_error(self):
		self.tnt.respond("CITY", "<searchError/>")
		self.assertResultError(self.make_api().validate_city(CITY_XML), TNTAPIError)

	def test_unparseable_response_is_unexpected(self):
		self.tnt.respond("CITY", "Service unavailable")
		self.assertResultError(self.make_api().validate_city(CITY_XML), TNTAPIUnexpectedResponseError)

	def test_connection_error_is_returned(self):
		error = requests.ConnectionError("TNT unreachable")
		self.tnt.raise_error("CITY", error)
		self.assertIs(self.make_api().validate_city(CITY_XML).error, error)
