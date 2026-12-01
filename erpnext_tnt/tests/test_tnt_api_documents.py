import frappe
import requests

from erpnext_tnt.exceptions import TNTAPIError, TNTAPIUnexpectedResponseError
from erpnext_tnt.tests.fake_tnt import ACCESS_CODE
from erpnext_tnt.tests.tnt_test_case import TNTTestCase

LABEL_COMMANDS = ("GET_LABEL", "GET_CONNOTE", "GET_MANIFEST")
ROUTING_LABEL_XML = "<labelRequest><consignment key='CON1'>Müller</consignment></labelRequest>"
TRACK_XML = "<TrackRequest><SearchCriteria><ConsignmentNumber>000003143</ConsignmentNumber></SearchCriteria></TrackRequest>"


class TestTNTAPILabels(TNTTestCase):
	def test_parses_consignment_batch(self):
		for command in LABEL_COMMANDS:
			with self.subTest(command=command):
				result = self.make_api(ACCESS_CODE).request_label_data(command_keyword=command)

				self.assertIsNone(result.error)
				self.assertEqual(result.data["CONSIGNMENTBATCH"]["CONSIGNMENT"]["CONNUMBER"], "GE000003143GB")
				self.assertEqual(self.tnt.payloads(command), [f"{command}:{ACCESS_CODE}"])

	def test_rejects_unknown_command(self):
		self.assertRaises(
			frappe.ValidationError,
			self.make_api(ACCESS_CODE).request_label_data,
			command_keyword="GET_INVOICE",
		)

	def test_error_document_is_api_error(self):
		self.tnt.respond_with_fixture("GET_LABEL", "ship_error.xml")
		self.assertResultError(self.request_label(), TNTAPIError)

	def test_runtime_error_is_api_error(self):
		self.tnt.respond_with_fixture("GET_CONNOTE", "runtime_error.xml")
		self.assertResultError(self.request_label("GET_CONNOTE"), TNTAPIError)

	def test_unparseable_response_is_unexpected(self):
		self.tnt.respond("GET_MANIFEST", "Service unavailable")
		self.assertResultError(self.request_label("GET_MANIFEST"), TNTAPIUnexpectedResponseError)

	def test_connection_error_is_returned(self):
		error = requests.ConnectionError("TNT unreachable")
		self.tnt.raise_error("GET_LABEL", error)
		self.assertIs(self.request_label().error, error)

	def request_label(self, command: str = "GET_LABEL"):
		return self.make_api(ACCESS_CODE).request_label_data(command_keyword=command)


class TestTNTAPIRoutingLabel(TNTTestCase):
	def test_parses_label_response(self):
		result = self.make_api().request_routing_label_data(ROUTING_LABEL_XML)
		consignment = result.data["labelResponse"]["consignment"]

		self.assertIsNone(result.error)
		self.assertEqual(consignment["@key"], "CON1")
		self.assertIn("consignmentLabelData", consignment)

	def test_posts_utf8_xml(self):
		self.make_api().request_routing_label_data(ROUTING_LABEL_XML)
		self.assertEqual(self.tnt.payloads("ROUTING_LABEL"), [ROUTING_LABEL_XML])

	def test_broken_rules_are_api_error(self):
		self.tnt.respond_with_fixture("ROUTING_LABEL", "label_broken_rules.xml")
		self.assertResultError(self.make_api().request_routing_label_data(ROUTING_LABEL_XML), TNTAPIError)

	def test_fault_without_consignment_is_api_error(self):
		self.tnt.respond("ROUTING_LABEL", '<labelResponse><fault key="CON1"/></labelResponse>')
		self.assertResultError(self.make_api().request_routing_label_data(ROUTING_LABEL_XML), TNTAPIError)

	def test_unparseable_response_is_unexpected(self):
		self.tnt.respond("ROUTING_LABEL", "Error 406: Unable to process request message")
		self.assertResultError(
			self.make_api().request_routing_label_data(ROUTING_LABEL_XML), TNTAPIUnexpectedResponseError
		)

	def test_connection_error_is_returned(self):
		error = requests.ConnectionError("TNT unreachable")
		self.tnt.raise_error("ROUTING_LABEL", error)
		self.assertIs(self.make_api().request_routing_label_data(ROUTING_LABEL_XML).error, error)


class TestTNTAPITracking(TNTTestCase):
	def test_parses_consignment(self):
		result = self.make_api().request_tracking_data(TRACK_XML)
		consignment = result.data["TrackResponse"]["Consignment"]

		self.assertIsNone(result.error)
		self.assertEqual(consignment["SummaryCode"], "DEL")
		self.assertEqual(consignment["DeliveryDate"], {"@format": "YYYYMMDD", "#text": "20261203"})

	def test_posts_form_encoded_xml(self):
		self.make_api().request_tracking_data(TRACK_XML)
		self.assertEqual(self.tnt.payloads("TRACK"), [TRACK_XML])

	def test_runtime_error_is_api_error(self):
		self.tnt.respond_with_fixture("TRACK", "runtime_error.xml")
		self.assertResultError(self.make_api().request_tracking_data(TRACK_XML), TNTAPIError)

	def test_response_without_consignment_is_api_error(self):
		self.tnt.respond("TRACK", "<TrackResponse><Error><Code>1</Code></Error></TrackResponse>")
		self.assertResultError(self.make_api().request_tracking_data(TRACK_XML), TNTAPIError)

	def test_unparseable_response_is_unexpected(self):
		self.tnt.respond("TRACK", "Service unavailable")
		self.assertResultError(
			self.make_api().request_tracking_data(TRACK_XML), TNTAPIUnexpectedResponseError
		)

	def test_connection_error_is_returned(self):
		error = requests.ConnectionError("TNT unreachable")
		self.tnt.raise_error("TRACK", error)
		self.assertIs(self.make_api().request_tracking_data(TRACK_XML).error, error)
