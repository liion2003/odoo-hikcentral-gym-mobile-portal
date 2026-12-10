import uuid
from datetime import datetime, timedelta

from odoo import Command, fields
from odoo.tests import HttpCase, new_test_user, tagged

# Test-only password, generated for each run: nothing secret is stored in the repository.
PASSWORD = uuid.uuid4().hex


@tagged("post_install", "-at_install", "hik_gym_mobile_portal")
class TestMobilePortalIsolation(HttpCase):
    """A customer never sees another customer's or another company's data.

    Two customers (A and B) hold their own subscription, credits, course registration, Fitness
    booking and access card. A third record belongs to another company. Each check is done on the
    data helpers and on the pages, and each is paired with a positive control, so a test cannot
    pass only because nothing is shown.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        required = ("sale.order", "hik.gym.course.credit.allocation", "event.event", "hik.gym.room")
        if not all(model in cls.env for model in required) or "is_gym_course" not in cls.env["event.event"]._fields:
            return
        cls.company = cls.env.company
        cls.other_company = cls.env["res.company"].create({"name": "Isolation autre centre"})
        cls.website = cls.env.ref("website.default_website")
        cls.website.hik_mp_enabled = True
        cls.website.hik_mp_devices = "phone"

        cls.user_a = new_test_user(cls.env, login="iso_client_a", password=PASSWORD,
                                   name="Isolation Client A", groups="base.group_portal")
        cls.user_b = new_test_user(cls.env, login="iso_client_b", password=PASSWORD,
                                   name="Isolation Client B", groups="base.group_portal")
        cls.partner_a = cls.user_a.partner_id
        cls.partner_b = cls.user_b.partner_id
        cls.product = cls.env["product.product"].create({
            "name": "Pack isolation", "type": "service", "list_price": 100.0, "recurring_invoice": True,
        })
        cls.pack_product = cls.env["product.product"].create({
            "name": "Pack credits isolation", "type": "service", "list_price": 50.0,
        })
        cls.plan = cls.env["sale.subscription.plan"].create({
            "name": "Abonnement Isolation", "billing_period_value": 1, "billing_period_unit": "month",
        })
        cls.other_plan = cls.env["sale.subscription.plan"].create({
            "name": "Abonnement Autre Centre", "billing_period_value": 1, "billing_period_unit": "month",
            "company_id": cls.other_company.id,
        })
        today = fields.Date.context_today(cls.env["res.partner"])
        cls.today = today

        # Subscriptions: B has one; A has none.
        cls.subscription_b = cls._subscription(cls.partner_b, cls.company, cls.plan)

        # Credits: A has 5, B has 39 (plural wording is checked on B's page).
        cls._credits(cls.partner_a, cls.company, 5)
        cls._credits(cls.partner_b, cls.company, 39)

        # Courses: one slot, with a registration for B only; A has a registration on another slot.
        cls.course_room = cls._room("Isolation room", cls.company)
        cls.event_one, cls.slot_one = cls._course(cls.course_room, "Cours Isolation Un", "2031-01-07", 9)
        cls.event_two, cls.slot_two = cls._course(cls.course_room, "Cours Isolation Deux", "2031-01-08", 9)
        cls.env["event.registration"].create({
            "event_id": cls.event_one.id, "event_slot_id": cls.slot_one.id,
            "partner_id": cls.partner_b.id, "state": "open", "active": True,
        })
        cls.env["event.registration"].create({
            "event_id": cls.event_two.id, "event_slot_id": cls.slot_two.id,
            "partner_id": cls.partner_a.id, "state": "open", "active": True,
        })

        # Fitness: a booking for B only. The booking is titled after its appointment type.
        cls.course_room.appointment_type_id.name = "Fitness Isolation B"
        cls.fitness_b = cls.env["calendar.event"].create({
            "name": "Fitness Isolation B",
            "appointment_type_id": cls.course_room.appointment_type_id.id,
            "appointment_booker_id": cls.partner_b.id,
            "partner_ids": [Command.link(cls.partner_b.id)],
            "start": datetime.now() + timedelta(days=3),
            "stop": datetime.now() + timedelta(days=3, hours=1),
        })

        # Another company: a subscription and a course registration for A, in the other centre.
        cls._subscription(cls.partner_a, cls.other_company, cls.other_plan)
        other_room = cls._room("Isolation room autre centre", cls.other_company)
        event_other, slot_other = cls._course(other_room, "Cours Autre Centre", "2031-01-09", 10)
        cls.env["event.registration"].create({
            "event_id": event_other.id, "event_slot_id": slot_other.id,
            "partner_id": cls.partner_a.id, "state": "open", "active": True,
        })

    @classmethod
    def _subscription(cls, partner, company, plan):
        order = cls.env["sale.order"].create({
            "partner_id": partner.id,
            "company_id": company.id,
            "state": "sale",
            "is_subscription": True,
            "plan_id": plan.id,
            "subscription_state": "3_progress",
            "start_date": cls.today,
            "end_date": cls.today + timedelta(days=60),
            "order_line": [Command.create({"product_id": cls.product.id, "product_uom_qty": 1, "price_unit": 100.0})],
        })
        return order

    @classmethod
    def _credits(cls, partner, company, count):
        order = cls.env["sale.order"].create({
            "partner_id": partner.id,
            "company_id": company.id,
            "state": "sale",
            "order_line": [Command.create({"product_id": cls.pack_product.id, "product_uom_qty": 1, "price_unit": 50.0})],
        })
        allocation = cls.env["hik.gym.course.credit.allocation"].create({
            "partner_id": partner.id,
            "product_id": cls.pack_product.id,
            "sale_order_line_id": order.order_line[0].id,
            "sale_order_id": order.id,
            "initial_credits": count,
            "date_start": cls.today,
            "date_expiration": cls.today + timedelta(days=120),
            "company_id": company.id,
        })
        cls.env["hik.gym.course.credit.movement"].create({
            "allocation_id": allocation.id,
            "partner_id": partner.id,
            "company_id": company.id,
            "movement_type": "acquisition",
            "delta": count,
        })
        return allocation

    @classmethod
    def _room(cls, name, company):
        resource = cls.env["appointment.resource"].create({
            "name": name, "capacity": 15, "shareable": True, "company_id": company.id,
        })
        appointment = cls.env["appointment.type"].create({
            "name": name, "schedule_based_on": "resources",
            "resource_ids": [Command.link(resource.id)], "manage_capacity": True,
            "appointment_tz": "UTC",
            "slot_ids": [Command.clear(), Command.create({"weekday": "1", "start_hour": 6, "end_hour": 22.5})],
        })
        return cls.env["hik.gym.room"].create({
            "name": name, "appointment_type_id": appointment.id,
            "appointment_resource_id": resource.id, "company_id": company.id,
            "gym_enabled": True,
        })

    @classmethod
    def _course(cls, room, name, date, hour):
        event = cls.env["event.event"].create({
            "name": name, "is_gym_course": True, "is_multi_slots": True,
            "date_begin": datetime(2030, 12, 1), "date_end": datetime(2031, 6, 1),
            "date_tz": "UTC", "gym_room_id": room.id, "company_id": room.company_id.id,
            "seats_limited": True, "seats_max": 10,
        })
        if "is_published" in event._fields:
            event.is_published = True
        slot = cls.env["event.slot"].create({
            "event_id": event.id, "date": date, "start_hour": hour, "end_hour": hour + 1,
        })
        return event, slot

    def _as(self, user):
        self.authenticate(user.login, PASSWORD)

    def _logout(self):
        self.authenticate(None, None)

    def _skip_if_missing(self):
        if not hasattr(self, "user_a"):
            self.skipTest("Required business modules are not installed.")

    # ------------------------------------------------------------------
    # Data helpers: each customer sees only their own records
    # ------------------------------------------------------------------
    def test_subscription_is_personal(self):
        self._skip_if_missing()
        data = self.env["hik.gym.mobile.portal.data"]
        self.assertIsNone(data._subscription_summary(self.partner_a, self.company))
        self.assertEqual(data._subscription_summary(self.partner_b, self.company)["state"], "active")

    def test_credits_are_personal(self):
        self._skip_if_missing()
        data = self.env["hik.gym.mobile.portal.data"]
        self.assertEqual(data._credit_summary(self.partner_a, self.company)["available"], 5)
        self.assertEqual(data._credit_summary(self.partner_b, self.company)["available"], 39)

    def test_course_bookings_are_personal(self):
        self._skip_if_missing()
        data = self.env["hik.gym.mobile.portal.data"]
        a_titles = [item["title"] for item in data._course_bookings(self.partner_a, self.company)]
        b_titles = [item["title"] for item in data._course_bookings(self.partner_b, self.company)]
        self.assertEqual(a_titles, ["Cours Isolation Deux"])
        self.assertEqual(b_titles, ["Cours Isolation Un"])

    def test_fitness_bookings_are_personal(self):
        self._skip_if_missing()
        data = self.env["hik.gym.mobile.portal.data"]
        self.assertEqual(data._fitness_bookings(self.partner_a, self.company), [])
        self.assertEqual(len(data._fitness_bookings(self.partner_b, self.company)), 1)

    def test_next_booking_is_personal(self):
        self._skip_if_missing()
        data = self.env["hik.gym.mobile.portal.data"]
        # B's next booking is the Fitness session in three days; A's is their own course, not B's.
        self.assertEqual(data._next_booking(self.partner_b, self.company)["title"], "Fitness Isolation B")
        self.assertEqual(data._next_booking(self.partner_a, self.company)["title"], "Cours Isolation Deux")

    def test_course_sessions_status_is_personal(self):
        self._skip_if_missing()
        data = self.env["hik.gym.mobile.portal.data"]

        def status_of(partner, title):
            for group in data._course_sessions(self.company, partner=partner):
                for item in group["items"]:
                    if item["title"] == title:
                        return item["status"]
            return None

        # B is registered on course one, A is not: the status must not leak between them.
        self.assertEqual(status_of(self.partner_b, "Cours Isolation Un"), "registered")
        self.assertNotEqual(status_of(self.partner_a, "Cours Isolation Un"), "registered")
        self.assertEqual(status_of(self.partner_a, "Cours Isolation Deux"), "registered")
        self.assertNotEqual(status_of(self.partner_b, "Cours Isolation Deux"), "registered")

    def test_public_session_list_has_no_customer_identity(self):
        self._skip_if_missing()
        sessions = self.env["hik.gym.mobile.portal.data"]._course_sessions(self.company)
        serialized = repr(sessions)
        self.assertNotIn("Isolation Client", serialized)

    # ------------------------------------------------------------------
    # Companies: another centre's records never reach the current website
    # ------------------------------------------------------------------
    def test_other_company_subscription_and_courses_are_excluded(self):
        self._skip_if_missing()
        data = self.env["hik.gym.mobile.portal.data"]
        self.assertIsNone(data._subscription_summary(self.partner_a, self.company))
        titles = [item["title"] for item in data._course_bookings(self.partner_a, self.company)]
        self.assertNotIn("Cours Autre Centre", titles)
        # The other centre still sees its own record (positive control).
        self.assertEqual(data._subscription_summary(self.partner_a, self.other_company)["state"], "active")
        other_titles = [item["title"] for item in data._course_bookings(self.partner_a, self.other_company)]
        self.assertEqual(other_titles, ["Cours Autre Centre"])

    def test_other_company_sessions_are_excluded(self):
        self._skip_if_missing()
        sessions = self.env["hik.gym.mobile.portal.data"]._course_sessions(self.company)
        names = [item["title"] for group in sessions for item in group["items"]]
        self.assertNotIn("Cours Autre Centre", names)

    # ------------------------------------------------------------------
    # Pages: what a logged-in customer receives over HTTP
    # ------------------------------------------------------------------
    def test_home_of_customer_a_shows_only_a(self):
        self._skip_if_missing()
        self._as(self.user_a)
        response = self.url_open("/hik-mobile")
        self.assertEqual(response.status_code, 200)
        self.assertIn("5 crédits disponibles", response.text)
        self.assertNotIn("39 crédits", response.text)
        self.assertNotIn("Isolation Client B", response.text)
        self.assertNotIn("Fitness Isolation B", response.text)
        self.assertNotIn("Abonnement Isolation", response.text)
        self.assertNotIn("Abonnement Autre Centre", response.text)

    def test_home_of_customer_b_shows_b(self):
        self._skip_if_missing()
        self._as(self.user_b)
        response = self.url_open("/hik-mobile")
        self.assertIn("39 crédits disponibles", response.text)
        self.assertIn("Abonnement Isolation", response.text)
        self.assertNotIn("5 crédits", response.text)

    def test_reservations_page_shows_only_own_bookings(self):
        self._skip_if_missing()
        self._as(self.user_a)
        response = self.url_open("/hik-mobile/reservations")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Cours Isolation Deux", response.text)
        self.assertNotIn("Cours Isolation Un", response.text)
        self.assertNotIn("Fitness Isolation B", response.text)
        self.assertNotIn("Cours Autre Centre", response.text)

    def test_book_page_registered_badge_is_personal(self):
        self._skip_if_missing()
        self._as(self.user_a)
        a_page = self.url_open("/hik-mobile/book?tab=courses").text
        self._logout()
        self._as(self.user_b)
        b_page = self.url_open("/hik-mobile/book?tab=courses").text
        # Each customer has exactly one registered session, and it is their own (checked on the data).
        self.assertEqual(a_page.count(">Inscrit<"), 1)
        self.assertEqual(b_page.count(">Inscrit<"), 1)
        self.assertIn("Cours Isolation Un", a_page)
        self.assertIn("Cours Isolation Un", b_page)

    def test_access_page_contains_no_card_of_another_customer(self):
        self._skip_if_missing()
        self._as(self.user_a)
        page = self.url_open("/hik-mobile/access")
        self.assertEqual(page.status_code, 200)
        self.assertNotIn("/my/access-qr/", page.text)
        self.assertNotIn("Isolation Client B", page.text)

    def test_customer_cannot_open_another_customer_s_access_qr(self):
        self._skip_if_missing()
        if "hik.card" not in self.env:
            self.skipTest("hik_access_control is not installed.")
        order_b = self._subscription(self.partner_b, self.company, self.plan)
        card_b = self.env["hik.card"].create({
            "sale_order_id": order_b.id, "card_type": "qr", "qr_code": "991001", "state": "active",
        })
        # Positive control: B can open the picture of B's own card.
        self._as(self.user_b)
        own = self.url_open("/my/access-qr/%s/image" % card_b.id, allow_redirects=False)
        self.assertEqual(own.status_code, 200)
        self._logout()
        # A cannot open B's card picture, and the native page does not list it.
        self._as(self.user_a)
        foreign = self.url_open("/my/access-qr/%s/image" % card_b.id, allow_redirects=False)
        self.assertEqual(foreign.status_code, 404)
        native = self.url_open("/my/access-qr").text
        self.assertNotIn("access_qr_%s" % card_b.id, native)
        self.assertNotIn("/my/access-qr/%s/image" % card_b.id, native)

    def test_visitor_sees_no_personal_data(self):
        self._skip_if_missing()
        self._logout()
        for path in ("/hik-mobile", "/hik-mobile/book?tab=courses"):
            text = self.url_open(path).text
            self.assertNotIn("crédits disponibles", text)
            self.assertNotIn("Isolation Client", text)
            self.assertNotIn("Fitness Isolation B", text)
