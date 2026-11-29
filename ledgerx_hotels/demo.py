"""Demo data for the Hotels app: a hotel in Egypt, Saudi Arabia and the UAE with room types, rooms, season and corporate rates, a promotion,
restaurant services, guests, reservations in every state (checked out, in house, confirmed, cancelled, no show), guest folios with charges and
multi-currency payments, a corporate (Delta Trading) monthly billing case, housekeeping, a maintenance request and guest requests.

    bench --site mysite.localhost execute ledgerx_hotels.demo.run

Run ledgerx.demo.foundation first (companies, cost centers, employees). Take a backup first.
Idempotent: every record is looked up by its natural key (reservations by a 'Demo <key>' tag in their special requests) before it is created.
Every step commits on its own and reports its result; failures are logged in Error Log under titles starting 'Demo hotels'.
All stays are dated relative to today, so run it on the day of the demo. Reservations go through the app's own actions
(confirm, check in, add charge, add payment, check out), so invoices and Payment Entries are the app's own.
"""
import frappe
from frappe.utils import add_days, flt, nowdate

from ledgerx.shared import run_each
from ledgerx_hotels.engine import billing, currency

EGYPT, SAUDI, UAE = "LedgerX Egypt", "LedgerX Saudi", "LedgerX UAE"
SEASON_BACK, SEASON_FWD = 60, 330

# hotel, company, stars, city, phone, email, address, currency, territory
HOTELS = [
	("Nile Pearl Hotel", EGYPT, "5", "Cairo", "+20 2 2578 4000", "reservations@nilepearl.example", "Corniche El Nil, Garden City, Cairo", "EGP", "Egypt"),
	("Najd Palace Hotel", SAUDI, "5", "Riyadh", "+966 11 488 2000", "reservations@najdpalace.example", "King Fahd Road, Al Olaya, Riyadh", "SAR", "Saudi Arabia"),
	("Marina Bay Hotel", UAE, "4", "Dubai", "+971 4 399 5000", "reservations@marinabay.example", "Marina Walk, Dubai Marina, Dubai", "AED", "United Arab Emirates"),
]
HOTEL = {h[0]: h for h in HOTELS}
# room type, max adults, max children, beds, description, base-rate factor
ROOM_TYPES = [
	("Standard Room", 2, 1, "1 King or 2 Twin", "Comfortable room, 32 sqm, city view", 1.0),
	("Deluxe Room", 3, 1, "1 King + sofa bed", "Spacious room, 42 sqm, river or sea view", 1.35),
	("Executive Suite", 4, 2, "1 King + 1 Queen", "Suite with living area, 75 sqm, lounge access", 2.4),
]
# room number per room type (index into ROOM_TYPES), floor
ROOMS = [("101", 0, "1"), ("102", 0, "1"), ("103", 0, "1"), ("104", 0, "1"), ("201", 1, "2"), ("202", 1, "2"), ("203", 1, "2"), ("301", 2, "3")]
BASE_RATE = {"EGP": 2200, "SAR": 450, "AED": 520}
MEAL_FACTOR = (1.0, 1.12, 1.35, 1.6, 1.95)  # room only, B&B, half board, full board, all inclusive
WEEKEND = {"EGP": ("3,4", 10), "SAR": ("3,4", 10), "AED": ("4,5", 15)}
CORPORATE = "Delta Trading"
CORP_FACTOR = 0.85

# outlet, hotel, type
OUTLETS = [("Nile Terrace Restaurant", "Nile Pearl Hotel", "Restaurant"), ("Najd Grill", "Najd Palace Hotel", "Restaurant"), ("Marina Lounge", "Marina Bay Hotel", "Bar")]
# service, charge type, currency, rate, outlet, taxable, meal period
SERVICES = [
	("Nile Terrace Dinner Buffet", "Meal", "EGP", 650, "Nile Terrace Restaurant", 1, "Dinner"),
	("Minibar Refreshments", "Minibar", "EGP", 180, None, 1, "Any"),
	("Laundry Express", "Laundry", "EGP", 240, None, 1, "Any"),
	("Airport Transfer Cairo", "Transport", "EGP", 900, None, 1, "Any"),
	("Najd Grill Dinner", "Meal", "SAR", 140, "Najd Grill", 1, "Dinner"),
	("Laundry Express Riyadh", "Laundry", "SAR", 45, None, 1, "Any"),
	("Marina Lounge Brunch", "Meal", "AED", 190, "Marina Lounge", 1, "Lunch"),
	("Spa Treatment Dubai", "Service", "AED", 420, None, 1, "Any"),
]
SERVICE = {s[0]: s for s in SERVICES}
PROMO = "DEMO-WELCOME10"

# guest key -> name, territory
GUESTS = {
	"karim": ("Karim Adel El-Sayed", "Egypt"), "salma": ("Salma Hossam Fathy", "Egypt"), "yasser": ("Yasser Mounir Abdelrahman", "Egypt"),
	"nadia": ("Nadia Samir Zaki", "Egypt"), "abdulaziz": ("Abdulaziz Saud Al-Qahtani", "Saudi Arabia"), "heba": ("Heba Wael Mostafa", "Egypt"),
	"tarek": ("Tarek Nabil Selim", "Egypt"), "hessa": ("Hessa Khalid Al-Otaibi", "Saudi Arabia"), "mishaal": ("Mishaal Fahad Al-Harbi", "Saudi Arabia"),
	"faisal": ("Faisal Turki Al-Dossary", "Saudi Arabia"), "rashid": ("Rashid Ahmed Al-Mazrouei", "United Arab Emirates"),
	"shamma": ("Shamma Hamdan Al-Ketbi", "United Arab Emirates"), "omar": ("Omar Jassim Al-Suwaidi", "United Arab Emirates"),
}

# key, guest, hotel, room type, check-in offset, check-out offset, meal plan, adults, children, source, promotion, request text, final state, extras
# extras: ("deposit", method, amount, typed-rate factor or None) | ("charge", service, qty) | ("settle", method)
RESERVATIONS = [
	("cai-karim", "karim", "Nile Pearl Hotel", "Deluxe Room", -6, -3, "Bed & Breakfast", 2, 0, "Direct", PROMO, "Late check-out requested", "out",
		[("deposit", "Cash EGP", 3000, None), ("charge", "Nile Terrace Dinner Buffet", 2), ("charge", "Minibar Refreshments", 2), ("charge", "Laundry Express", 1), ("settle", "Card EGP")]),
	("cai-salma", "salma", "Nile Pearl Hotel", "Standard Room", -2, 2, "Half Board", 2, 0, "Direct", None, "Quiet room away from the lift", "in",
		[("deposit", "Cash EGP", 2000, None), ("charge", "Nile Terrace Dinner Buffet", 1), ("charge", "Airport Transfer Cairo", 1)]),
	("cai-yasser", "yasser", "Nile Pearl Hotel", "Standard Room", -9, -5, "Bed & Breakfast", 1, 0, "Corporate", None, "Delta Trading business trip, company account", "out",
		[("charge", "Nile Terrace Dinner Buffet", 3), ("charge", "Laundry Express", 2)]),
	("cai-nadia", "nadia", "Nile Pearl Hotel", "Deluxe Room", -5, -3, "Bed & Breakfast", 1, 0, "Corporate", None, "Delta Trading training week, company account", "out",
		[("charge", "Nile Terrace Dinner Buffet", 2), ("charge", "Minibar Refreshments", 1)]),
	("cai-abdulaziz", "abdulaziz", "Nile Pearl Hotel", "Executive Suite", 10, 13, "All Inclusive", 2, 1, "Direct", None, "Family trip, deposit paid in Saudi riyal", "confirmed",
		[("deposit", "Cash SAR", 1500, 1.01)]),
	("cai-heba", "heba", "Nile Pearl Hotel", "Standard Room", 20, 22, "Room Only", 2, 0, "Direct", None, "Cancelled by the guest", "cancelled", []),
	("cai-tarek", "tarek", "Nile Pearl Hotel", "Standard Room", -4, -3, "Room Only", 1, 0, "Direct", None, "Did not arrive", "no_show", []),
	("ruh-hessa", "hessa", "Najd Palace Hotel", "Deluxe Room", -4, -1, "Half Board", 2, 0, "Direct", None, "Anniversary stay", "out",
		[("deposit", "Cash SAR", 500, None), ("charge", "Najd Grill Dinner", 2), ("charge", "Laundry Express Riyadh", 2), ("settle", "Cash SAR")]),
	("ruh-mishaal", "mishaal", "Najd Palace Hotel", "Executive Suite", -1, 3, "Bed & Breakfast", 2, 1, "Direct", None, "Extra bed for the child", "in",
		[("deposit", "Cash SAR", 1000, None), ("charge", "Najd Grill Dinner", 2)]),
	("ruh-faisal", "faisal", "Najd Palace Hotel", "Standard Room", 5, 7, "Room Only", 1, 0, "Direct", None, "", "confirmed", [("deposit", "Cash SAR", 300, None)]),
	("dxb-rashid", "rashid", "Marina Bay Hotel", "Deluxe Room", -3, -1, "Bed & Breakfast", 2, 0, "Direct", None, "Marina view", "out",
		[("charge", "Marina Lounge Brunch", 2), ("charge", "Spa Treatment Dubai", 1), ("settle", "Cash AED")]),
	("dxb-shamma", "shamma", "Marina Bay Hotel", "Executive Suite", 0, 2, "Half Board", 2, 0, "Direct", None, "Arrives today", "in",
		[("deposit", "Cash AED", 1000, None), ("charge", "Marina Lounge Brunch", 1)]),
	("dxb-omar", "omar", "Marina Bay Hotel", "Standard Room", 7, 10, "Room Only", 2, 0, "Direct", None, "", "confirmed", []),
]
STATE_RANK = {"Draft": 0, "Confirmed": 1, "Checked In": 2, "Checked Out": 3}
# room, hotel, task type, day offset, status, note
HOUSEKEEPING = [
	("202", "Nile Pearl Hotel", "Deep Clean", -7, "Done", "Quarterly deep clean, carpets and curtains"),
	("101", "Nile Pearl Hotel", "Daily Cleaning", 0, "Open", "Guest asked for extra towels"),
	("301", "Najd Palace Hotel", "Turndown", 0, "Open", "Evening turndown service"),
	("203", "Najd Palace Hotel", "Inspection", 0, "Open", "Pre-arrival inspection"),
	("301", "Marina Bay Hotel", "Turndown", 0, "Open", "VIP amenities: dates and Arabic coffee"),
	("201", "Marina Bay Hotel", "Cleaning After Departure", -1, "Done", "Checked, ready to sell"),
]
# hotel, room, area, issue, priority, block room
MAINTENANCE = [
	("Nile Pearl Hotel", "104", None, "Air conditioning not cooling, technician to replace the compressor fan", "High", 1),
	("Najd Palace Hotel", None, "Lobby", "Revolving door sensor is slow to react", "Normal", 0),
	("Marina Bay Hotel", "203", None, "Bathroom tap dripping", "Low", 0),
]
# reservation key, type, details, status
REQUESTS = [
	("cai-salma", "Request", "Demo: extra pillows and a baby cot", "Closed"),
	("cai-karim", "Compliment", "Demo: guest praised the breakfast and the front desk team", "Closed"),
	("ruh-mishaal", "Request", "Demo: extra bed and children's welcome pack", "In Progress"),
	("dxb-shamma", "Complaint", "Demo: noise from the pool bar in the evening", "Open"),
]


def _say(msg):
	print(msg)


def _insert(doc):
	return frappe.get_doc(doc).insert(ignore_permissions=True)


def _company():
	return frappe.db.get_single_value("Hotel Settings", "company")


def _abbr(company):
	return frappe.db.get_value("Company", company, "abbr")


def _customer_group():
	return "Individual" if frappe.db.exists("Customer Group", "Individual") else frappe.db.get_value("Customer Group", {"is_group": 0}, "name")


def _employee(company):
	return frappe.db.get_value("Employee", {"company": company, "status": "Active"}, "name")


# ------------------------------------------------------------------ settings and accounts
def _account(company, name, parent, account_type, cur=None, root_type=None):
	"""Account '<name> - <abbr>' (created if missing) under `parent` (an Account name)."""
	full = f"{name} - {_abbr(company)}"
	if frappe.db.exists("Account", full):
		return full
	doc = {"doctype": "Account", "account_name": name, "company": company, "parent_account": parent, "is_group": 0, "account_type": account_type}
	if cur:
		doc["account_currency"] = cur
	if root_type:
		doc["root_type"] = root_type
	_insert(doc)
	return full


def _tax_parent(company):
	p = frappe.db.get_value("Account", {"company": company, "account_name": "Duties and Taxes", "is_group": 1}, "name")
	return p or frappe.db.get_value("Account", {"company": company, "root_type": "Liability", "is_group": 1}, "name", order_by="lft desc")


def _settings_fill(_x):
	"""Fill Hotel Settings only where empty: company, cost center, price list, items, income and tax accounts."""
	s = frappe.get_doc("Hotel Settings")
	if not s.company and frappe.db.exists("Company", EGYPT):
		s.company = EGYPT
	company = s.company
	if not company:
		frappe.throw("Set a Company in Hotel Settings first")
	c = frappe.db.get_value("Company", company, ["default_income_account", "cost_center", "default_currency"], as_dict=True)
	if not s.base_currency:
		s.base_currency = c.default_currency
	if not s.cost_center:
		s.cost_center = c.cost_center
	if not s.room_income_account:
		s.room_income_account = c.default_income_account
	if not s.service_income_account:
		s.service_income_account = c.default_income_account
	parent = _tax_parent(company)
	for field, label in (("service_account", "Hotel Service Charge Payable"), ("vat_account", "Hotel VAT Payable"), ("fee_account", "Hotel Tourism Fee Payable")):
		if not s.get(field) and parent:
			s.set(field, _account(company, label, parent, "Tax"))
	s.save(ignore_permissions=True)
	frappe.clear_document_cache("Hotel Settings", "Hotel Settings")
	frappe.clear_cache(doctype="Hotel Settings")


def _methods(_x):
	"""Payment methods in the company currency and in Saudi riyal and Dirham, each on its own cash or bank account."""
	company = _company()
	ccy = currency.company_currency(company)
	cash, bank = frappe.db.get_value("Company", company, ["default_cash_account", "default_bank_account"])
	if not cash:
		frappe.throw(f"Company {company} has no default cash account")
	parent = frappe.db.get_value("Account", cash, "parent_account")
	mode = "Cash" if frappe.db.exists("Mode of Payment", "Cash") else None
	rows = [(f"Cash {ccy}", ccy, cash), (f"Card {ccy}", ccy, bank or cash)]
	for cur in ("SAR", "AED"):
		if cur != ccy:
			rows.append((f"Cash {cur}", cur, _account(company, f"Hotel Cash {cur}", parent, "Cash", cur)))
	for name, cur, acct in rows:
		if not frappe.db.exists("Hotel Payment Method", name):
			_insert({"doctype": "Hotel Payment Method", "method_name": name, "currency": cur, "account": acct, "mode_of_payment": mode, "enabled": 1})


# ------------------------------------------------------------------ property masters
def _hotel(name):
	_n, company, stars, city, phone, email, addr, _cur, _t = HOTEL[name]
	if frappe.db.exists("Hotel", name):
		return
	_insert({"doctype": "Hotel", "hotel_name": name, "company": company if frappe.db.exists("Company", company) else None, "stars": stars, "city": city,
		"phone": phone, "email": email, "address": addr})


def _room_type_id(hotel, name):
	return frappe.db.get_value("Room Type", {"hotel": hotel, "room_type_name": name}, "name")


def _room_types(hotel):
	for name, adults, kids, beds, desc, _f in ROOM_TYPES:
		if not _room_type_id(hotel, name):
			_insert({"doctype": "Room Type", "room_type_name": name, "hotel": hotel, "max_adults": adults, "max_children": kids, "beds": beds, "description": desc})


def _rooms(hotel):
	for number, ti, floor in ROOMS:
		if not frappe.db.exists("Hotel Room", {"hotel": hotel, "room_number": number}):
			_insert({"doctype": "Hotel Room", "room_number": number, "hotel": hotel, "room_type": _room_type_id(hotel, ROOM_TYPES[ti][0]), "floor": floor, "status": "Clean"})


def _plan_row(hotel, rt, plan_name, factor, applicable="Public", party=None, priority=0):
	cur = HOTEL[hotel][7]
	if frappe.db.exists("Rate Plan", {"hotel": hotel, "room_type": rt, "plan_name": plan_name}):
		return
	base = BASE_RATE[cur] * factor
	days, uplift = WEEKEND[cur]
	rt_factor = next(f for n, *_m, f in ROOM_TYPES if frappe.db.get_value("Room Type", rt, "room_type_name") == n)
	r = [round(base * rt_factor * m, -1 if cur == "EGP" else 0) for m in MEAL_FACTOR]
	_insert({"doctype": "Rate Plan", "plan_name": plan_name, "hotel": hotel, "room_type": rt, "enabled": 1, "valid_from": add_days(nowdate(), -SEASON_BACK),
		"valid_to": add_days(nowdate(), SEASON_FWD), "currency": cur, "applicable_to": applicable, "party": party, "priority": priority, "min_nights": 0,
		"rate_room_only": r[0], "rate_bb": r[1], "rate_hb": r[2], "rate_fb": r[3], "rate_ai": r[4], "weekend_uplift_pct": uplift, "weekend_days": days})


def _rates(hotel):
	for name, *_m in ROOM_TYPES:
		_plan_row(hotel, _room_type_id(hotel, name), f"Public Season - {name}", 1.0)
	if hotel == "Nile Pearl Hotel" and frappe.db.exists("Customer", CORPORATE):
		for name in ("Standard Room", "Deluxe Room"):
			_plan_row(hotel, _room_type_id(hotel, name), f"{CORPORATE} Corporate - {name}", CORP_FACTOR, "Corporate", CORPORATE, 5)


def _promotion(_x):
	if frappe.db.exists("Hotel Promotion", PROMO):
		return
	_insert({"doctype": "Hotel Promotion", "code": PROMO, "enabled": 1, "description": "Welcome offer: 10 percent off stays of two nights or more", "discount_type": "Percent",
		"discount_value": 10, "valid_from": add_days(nowdate(), -SEASON_BACK), "valid_to": add_days(nowdate(), SEASON_FWD), "min_nights": 2, "max_uses": 200})


def _outlet(i):
	name, hotel, kind = OUTLETS[int(i)]
	if not frappe.db.exists("Outlet", name):
		_insert({"doctype": "Outlet", "outlet_name": name, "hotel": hotel, "outlet_type": kind, "enabled": 1, "included_in_meal_plans": 1})


def _service(name):
	_n, kind, cur, rate, outlet, taxable, period = SERVICE[name]
	if not frappe.db.exists("Hotel Service Item", name):
		_insert({"doctype": "Hotel Service Item", "service_name": name, "charge_type": kind, "currency": cur, "default_rate": rate, "taxable": taxable, "outlet": outlet,
			"meal_period": period})


def _customer(name, territory):
	if not frappe.db.exists("Customer", name):
		_insert({"doctype": "Customer", "customer_name": name, "customer_type": "Individual", "customer_group": _customer_group(), "territory": territory})


def _guest(key):
	_customer(*GUESTS[key])


def _corporate(_x):
	if not frappe.db.exists("Customer", CORPORATE):
		group = "Commercial" if frappe.db.exists("Customer Group", "Commercial") else _customer_group()
		_insert({"doctype": "Customer", "customer_name": CORPORATE, "customer_type": "Company", "customer_group": group, "territory": "Egypt"})


# ------------------------------------------------------------------ stays
def _find(key):
	return frappe.db.get_value("Reservation", {"special_requests": ["like", f"Demo {key}:%"]}, "name")


def _folio_has_extras(folio_name):
	f = frappe.get_doc("Guest Folio", folio_name)
	return bool(f.payments) or any(c.charge_type in ("Meal", "Service", "Activity") for c in f.charges)


def _method_currency(method):
	return frappe.db.get_value("Hotel Payment Method", method, "currency")


def _extra(folio_name, op):
	folio = frappe.get_doc("Guest Folio", folio_name)
	kind = op[0]
	if kind == "charge":
		_n, svc, qty = op
		folio.add_charge(description=None, rate=SERVICE[svc][3], qty=qty, charge_type="Meal" if SERVICE[svc][1] == "Meal" else "Service", service_item=svc)
	elif kind == "deposit":
		_n, method, amount, typed = op
		conv = currency.rate(_method_currency(method), folio.currency)
		folio.add_payment("Deposit", method, amount, reference=f"DEP-{folio_name}", exchange_rate=round(conv * typed, 6) if typed else None)
	elif kind == "settle":
		folio.reload()
		if flt(folio.balance) > 0:
			conv = currency.rate(_method_currency(op[1]), folio.currency)
			folio.add_payment("Payment", op[1], round(flt(folio.balance) / conv + (0.005 if conv != 1 else 0), 2), reference=f"PAY-{folio_name}")


def _stay(i):
	key, guest, hotel, rtype, ci, co, meal, adults, kids, source, promo, text, final, extras = RESERVATIONS[int(i)]
	name = _find(key)
	if not name:
		doc = {"doctype": "Reservation", "guest": GUESTS[guest][0], "hotel": hotel, "check_in": add_days(nowdate(), ci), "check_out": add_days(nowdate(), co),
			"room_type": _room_type_id(hotel, rtype), "meal_plan": meal, "adults": adults, "children": kids, "currency": HOTEL[hotel][7], "source": source,
			"special_requests": f"Demo {key}: {text}", "promotion": promo}
		if source == "Corporate":
			doc.update({"source_party": CORPORATE, "bill_to": "Company or Agent"})
		name = _insert(doc).name
	res = frappe.get_doc("Reservation", name)
	rank = STATE_RANK.get(res.status)
	if rank is None:  # Cancelled / No Show already
		return
	if final == "cancelled":
		if res.status == "Draft":
			res.confirm()
			res.reload()
		res.cancel_reservation()
		return
	if final == "no_show":
		if res.status == "Draft":
			res.confirm()
			res.reload()
		res.mark_no_show()
		return
	if res.status == "Draft":
		res.confirm()
		res.reload()
	todo = [] if _folio_has_extras(res.folio) else list(extras)
	deposits = [o for o in todo if o[0] == "deposit"]
	rest = [o for o in todo if o[0] != "deposit"]
	for op in deposits:
		_extra(res.folio, op)
	if final in ("in", "out") and res.status == "Confirmed":
		res.check_in_guest()
		res.reload()
	if res.status == "Checked In":
		for op in rest:
			_extra(res.folio, op)
		if final == "out":
			res.check_out_guest()


def _bill_corporate(_x):
	"""One monthly invoice for Delta Trading's demo folios, through the app's own invoice builder (not every folio on the site)."""
	folios = []
	for r in frappe.get_all("Reservation", filters={"special_requests": ["like", "Demo %"], "source": "Corporate", "status": "Checked Out"}, pluck="folio"):
		f = frappe.get_doc("Guest Folio", r)
		if f.status == "To Bill":
			folios.append(f)
	groups = {}
	for f in folios:
		groups.setdefault((f.bill_to_customer, f.currency), []).append(f)
	for (customer, cur), fs in groups.items():
		inv = billing.build_invoice(customer, fs, cur)
		for f in fs:
			f.db_set({"sales_invoice": inv, "status": "Closed"})


def _corporate_payment(_x):
	"""Delta Trading pays the first folio of the monthly invoice by card."""
	key = RESERVATIONS[2][0]
	res = _find(key)
	folio = frappe.get_doc("Guest Folio", frappe.db.get_value("Reservation", res, "folio"))
	if folio.status != "Closed" or folio.payments or not folio.sales_invoice:
		return
	folio.add_payment("Payment", f"Card {currency.company_currency(folio.company)}", folio.balance, reference=f"DELTA-{folio.name}")


# ------------------------------------------------------------------ operations
def _room_id(hotel, number):
	return frappe.db.get_value("Hotel Room", {"hotel": hotel, "room_number": number}, "name")


def _housekeeping(i):
	number, hotel, kind, ago, status, note = HOUSEKEEPING[int(i)]
	room = _room_id(hotel, number)
	if frappe.db.exists("Housekeeping Task", {"room": room, "task_type": kind, "notes": note}):
		return
	_insert({"doctype": "Housekeeping Task", "room": room, "task_type": kind, "task_date": add_days(nowdate(), ago), "status": status, "notes": note,
		"assigned_to": _employee(HOTEL[hotel][1])})


def _maintenance(i):
	hotel, number, area, issue, prio, block = MAINTENANCE[int(i)]
	room = _room_id(hotel, number) if number else None
	if frappe.db.exists("Maintenance Request", {"issue": issue}):
		return
	_insert({"doctype": "Maintenance Request", "room": room, "area": area, "issue": issue, "priority": prio, "status": "Open", "block_room": block,
		"assigned_to": _employee(HOTEL[hotel][1])})


def _guest_request(i):
	key, kind, details, status = REQUESTS[int(i)]
	if frappe.db.exists("Guest Request", {"details": details}):
		return
	res = frappe.db.get_value("Reservation", _find(key), ["name", "room", "hotel"], as_dict=True)
	_insert({"doctype": "Guest Request", "reservation": res.name, "room": res.room, "request_type": kind, "details": details, "status": status,
		"assigned_to": _employee(HOTEL[res.hotel][1]), "outcome": "Handled by the front desk the same day" if status == "Closed" else None})


def _idx(seq):
	return [str(i) for i in range(len(seq))]


STEPS = [
	("Settings and accounts", _settings_fill, [1]),
	("Payment methods", _methods, [1]),
	("Hotels", _hotel, [h[0] for h in HOTELS]),
	("Room types", _room_types, [h[0] for h in HOTELS]),
	("Rooms", _rooms, [h[0] for h in HOTELS]),
	("Corporate customer", _corporate, [1]),
	("Season and corporate rates", _rates, [h[0] for h in HOTELS]),
	("Promotion", _promotion, [1]),
	("Outlets", _outlet, _idx(OUTLETS)),
	("Service items", _service, [s[0] for s in SERVICES]),
	("Guests", _guest, list(GUESTS)),
	("Reservations, folios, check-in and check-out", _stay, _idx(RESERVATIONS)),
	("Corporate monthly invoice", _bill_corporate, [1]),
	("Corporate payment", _corporate_payment, [1]),
	("Housekeeping tasks", _housekeeping, _idx(HOUSEKEEPING)),
	("Maintenance requests", _maintenance, _idx(MAINTENANCE)),
	("Guest requests", _guest_request, _idx(REQUESTS)),
]


def run():
	_say("Hotels demo data")
	failed_any = False
	for label, fn, items in STEPS:
		done, failed = run_each(items, fn, f"Demo hotels: {label}")
		failed_any = failed_any or bool(failed)
		_say(f"  {label}: {len(done)} ok, {len(failed)} failed")
	if failed_any:
		_say("Some steps failed. Open Error Log (titles start with 'Demo hotels') and send me the errors.")
	else:
		_say("Done. Open the Hotels workspace: occupancy, arrivals and departures, open folios and revenue by department are filled.")
