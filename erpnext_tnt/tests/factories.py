import frappe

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


def setup_tnt_settings(**overrides):
	settings = frappe.get_single("TNT Settings")
	settings.update({**TNT_SETTINGS, **overrides})
	settings.save()
	return settings
