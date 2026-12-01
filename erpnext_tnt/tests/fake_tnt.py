import urllib.parse
from pathlib import Path
from unittest.mock import patch

import frappe
import requests

FIXTURES = Path(__file__).parent / "fixtures"

SHIPPING_COMMANDS = ("GET_RESULT", "GET_LABEL", "GET_CONNOTE", "GET_MANIFEST")

ENDPOINT_ROUTES = {
	"express_connect_pricing_endpoint": "PRICE",
	"express_connect_lookup_endpoint": "CITY",
	"express_label_endpoint": "ROUTING_LABEL",
	"express_connect_tracking_endpoint": "TRACK",
}

DEFAULT_FIXTURES = {
	"GET_RESULT": "ship_result.xml",
	"GET_LABEL": "address_label.xml",
	"GET_CONNOTE": "consignment_note.xml",
	"GET_MANIFEST": "manifest.xml",
	"PRICE": "price_response.xml",
	"CITY": "city_lookup.xml",
	"ROUTING_LABEL": "routing_label.xml",
	"TRACK": "tracking.xml",
}

ACCESS_CODE = "123456789"


def read_fixture(name: str) -> str:
	return (FIXTURES / name).read_text()


def make_response(text: str, status_code: int = 200) -> requests.Response:
	response = requests.Response()
	response.status_code = status_code
	response._content = text.encode()
	response.encoding = "utf-8"
	return response


def decode_payload(data: str | bytes) -> str:
	if isinstance(data, bytes):
		data = data.decode()
	if data.startswith("xml_in="):
		return urllib.parse.unquote(data.removeprefix("xml_in="))
	return data


class FakeTNT:
	"""Answers `requests.request` calls like the TNT endpoints in TNT Settings do."""

	def __init__(self):
		settings = frappe.get_cached_doc("TNT Settings")
		self.shipping_endpoint = settings.express_connect_shipping_endpoint
		self.routes = {settings.get(field): route for field, route in ENDPOINT_ROUTES.items()}
		self.responses = {route: (read_fixture(name), 200) for route, name in DEFAULT_FIXTURES.items()}
		self.responses["SHIP"] = (f"COMPLETE:{ACCESS_CODE}", 200)
		self.calls = []

	def patch(self):
		return patch("erpnext_tnt.tnt.tnt_api.requests.request", side_effect=self)

	def respond(self, route: str, text: str, status_code: int = 200):
		self.responses[route] = (text, status_code)

	def respond_with_fixture(self, route: str, name: str):
		self.respond(route, read_fixture(name))

	def raise_error(self, route: str, error: Exception):
		self.responses[route] = error

	def payloads(self, route: str) -> list[str]:
		return [payload for called_route, payload in self.calls if called_route == route]

	def __call__(self, method, url, data=None, **kwargs):
		route, payload = self.resolve(url, data)
		self.calls.append((route, payload))
		response = self.responses[route]
		if isinstance(response, Exception):
			raise response
		return make_response(*response)

	def resolve(self, url: str, data: str | bytes) -> tuple[str, str]:
		payload = decode_payload(data)
		if url != self.shipping_endpoint:
			return self.routes[url], payload
		command = payload.partition(":")[0]
		return (command if command in SHIPPING_COMMANDS else "SHIP"), payload
