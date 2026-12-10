from odoo import api, fields, models
from odoo.tools.misc import format_date, format_datetime

# subscription_state values of sale_subscription: "active" means the contract is running now.
ACTIVE_SUBSCRIPTION_STATES = ("3_progress", "4_paused")
ENDED_SUBSCRIPTION_STATES = ("6_churn",)


class HikGymMobilePortalData(models.AbstractModel):
    """Read-only figures for the mobile portal.

    Customer methods take the partner whose data is shown (the controllers always pass the partner
    of the connected user, never a value sent by the browser) and the company of the website, so a
    customer never sees another company's records. Business rules are read from existing fields;
    nothing here writes, creates an access right or calls HikCentral.
    """

    _name = "hik.gym.mobile.portal.data"
    _description = "Mobile portal dashboard data"

    @api.model
    def _has_field(self, model, field):
        return model in self.env and field in self.env[model]._fields

    @api.model
    def _tz(self):
        return self.env.user.tz or "UTC"

    @api.model
    def credit_label(self, count):
        """Customer-facing wording for a number of course credits (singular and plural)."""
        if count <= 0:
            return "Aucun crédit disponible"
        if count == 1:
            return "1 crédit disponible"
        return "%s crédits disponibles" % count

    # ------------------------------------------------------------------
    # Subscription and credits
    # ------------------------------------------------------------------
    @api.model
    def _subscription_summary(self, partner, company):
        """Status of the customer's subscription in this company, or ``None`` if there is none."""
        if not partner or "sale.order" not in self.env:
            return None
        today = fields.Date.context_today(self)
        orders = self.env["sale.order"].sudo().search([
            ("partner_id", "=", partner.id),
            ("company_id", "=", company.id),
            ("is_subscription", "=", True),
            ("subscription_state", "in", ACTIVE_SUBSCRIPTION_STATES + ENDED_SUBSCRIPTION_STATES),
        ], order="id desc")
        if not orders:
            return None
        running = orders.filtered(
            lambda order: order.subscription_state in ACTIVE_SUBSCRIPTION_STATES
            and (not order.end_date or order.end_date >= today)
        )
        if running:
            order = running.sorted(lambda o: o.next_invoice_date or fields.Date.max)[0]
            state = "paused" if order.subscription_state == "4_paused" else "active"
        else:
            order = orders[0]
            state = "expired"
        plan = order.plan_id if "plan_id" in order._fields else False
        next_date = order.next_invoice_date if state != "expired" else False
        return {
            "state": state,
            "name": plan.name if plan else order.name,
            "next_txt": format_date(self.env, next_date) if next_date else "",
            "end_txt": format_date(self.env, order.end_date) if order.end_date else "",
        }

    @api.model
    def _credit_summary(self, partner, company):
        """Usable course credits: the ledger-based ``available_credits`` of non-expired packs."""
        if not partner or "hik.gym.course.credit.allocation" not in self.env:
            return None
        allocations = self.env["hik.gym.course.credit.allocation"].sudo().search([
            ("partner_id", "=", partner.id),
            ("company_id", "=", company.id),
            ("is_expired", "=", False),
        ])
        available = sum(allocations.mapped("available_credits"))
        expirations = [date for date in allocations.mapped("date_expiration") if date]
        expiration = min(expirations) if expirations else False
        return {
            "available": available,
            "label": self.credit_label(available),
            "expiration_txt": format_date(self.env, expiration) if expiration else "",
        }

    # ------------------------------------------------------------------
    # Bookings of the customer
    # ------------------------------------------------------------------
    @api.model
    def _course_bookings(self, partner, company, upcoming=True, limit=50):
        """Gym course registrations of the partner in this company, as plain dicts."""
        if not partner or "event.registration" not in self.env or not self._has_field("event.event", "is_gym_course"):
            return []
        now = fields.Datetime.now()
        registrations = self.env["event.registration"].sudo().search([
            ("partner_id", "=", partner.id),
            ("event_id.is_gym_course", "=", True),
            ("event_id.company_id", "=", company.id),
            ("active", "=", True),
        ])
        items = []
        for registration in registrations:
            start = registration.event_slot_id.start_datetime or registration.event_id.date_begin
            stop = registration.event_slot_id.end_datetime or registration.event_id.date_end
            if not start or (start >= now) != upcoming:
                continue
            items.append({
                "kind": "course",
                "id": registration.id,
                "title": registration.event_id.name,
                "start": start,
                "stop": stop,
                "cancelled": registration.state == "cancel",
                "coach": registration.event_id.coach_partner_id.name if self._has_field("event.event", "coach_partner_id") else "",
                "url": "/my/courses/%s" % registration.id,
            })
        return self._sort_bookings(items, upcoming, limit)

    @api.model
    def _fitness_bookings(self, partner, company, upcoming=True, limit=50):
        """Fitness room bookings (appointment events linked to a gym room of this company)."""
        if not partner or "hik.gym.room" not in self.env:
            return []
        rooms = self.env["hik.gym.room"].sudo().search([
            ("active", "=", True), ("gym_enabled", "=", True), ("company_id", "=", company.id),
        ])
        type_ids = rooms.appointment_type_id.ids
        if not type_ids:
            return []
        domain = [
            ("appointment_booker_id", "=", partner.id),
            ("appointment_type_id", "in", type_ids),
            ("start", ">=" if upcoming else "<", fields.Datetime.now()),
        ]
        if self._has_field("calendar.event", "company_id"):
            domain.append(("company_id", "=", company.id))
        events = self.env["calendar.event"].sudo().search(domain)
        items = [{
            "kind": "fitness",
            "id": event.id,
            "title": event.appointment_type_id.name or event.name,
            "start": event.start,
            "stop": event.stop,
            "cancelled": False,
            "coach": "",
            "url": "/my/appointments",
        } for event in events]
        return self._sort_bookings(items, upcoming, limit)

    @api.model
    def _sort_bookings(self, items, upcoming, limit):
        """Sort, cut and add display strings in the connected user's timezone."""
        items.sort(key=lambda item: item["start"], reverse=not upcoming)
        items = items[:limit]
        tz = self._tz()
        for item in items:
            item["date_txt"] = format_datetime(self.env, item["start"], tz=tz, dt_format="EEEE d MMMM yyyy")
            item["time_txt"] = format_datetime(self.env, item["start"], tz=tz, dt_format="HH:mm")
            item["end_txt"] = format_datetime(self.env, item["stop"], tz=tz, dt_format="HH:mm") if item["stop"] else ""
        return items

    @api.model
    def _next_booking(self, partner, company, include_fitness=True):
        """Earliest upcoming, non-cancelled booking, or ``None``."""
        items = self._course_bookings(partner, company, upcoming=True)
        if include_fitness:
            items += self._fitness_bookings(partner, company, upcoming=True)
        items = [item for item in items if not item["cancelled"]]
        if not items:
            return None
        return sorted(items, key=lambda item: item["start"])[0]

    # ------------------------------------------------------------------
    # Course sessions offered by the centre (booking screen)
    # ------------------------------------------------------------------
    @api.model
    def _course_sessions(self, company, partner=None, limit=80):
        """Upcoming published course sessions of the company, grouped by day.

        Public information only (name, time, coach, seats). ``status`` tells whether the connected
        partner already holds a registration, whether the session is full, or whether it is open.
        Booking itself goes through the native event page.
        """
        if "event.slot" not in self.env or not self._has_field("event.event", "is_gym_course"):
            return []
        domain = [
            ("event_id.is_gym_course", "=", True),
            ("event_id.company_id", "=", company.id),
            ("start_datetime", ">=", fields.Datetime.now()),
        ]
        if self._has_field("event.event", "is_published"):
            domain.append(("event_id.is_published", "=", True))
        slots = self.env["event.slot"].sudo().search(domain, order="start_datetime", limit=limit)
        registered_slot_ids = set()
        if partner and slots:
            registered_slot_ids = set(self.env["event.registration"].sudo().search([
                ("partner_id", "=", partner.id),
                ("event_slot_id", "in", slots.ids),
                ("state", "!=", "cancel"),
                ("active", "=", True),
            ]).mapped("event_slot_id").ids)
        tz = self._tz()
        days, groups = [], {}
        for slot in slots:
            event = slot.event_id
            limited = bool(event.seats_limited)
            if slot.id in registered_slot_ids:
                status = "registered"
            elif limited and slot.seats_available <= 0:
                status = "full"
            else:
                status = "open"
            day = format_datetime(self.env, slot.start_datetime, tz=tz, dt_format="EEEE d MMMM")
            if day not in groups:
                groups[day] = []
                days.append(day)
            groups[day].append({
                "title": event.name,
                "time_txt": format_datetime(self.env, slot.start_datetime, tz=tz, dt_format="HH:mm"),
                "end_txt": format_datetime(self.env, slot.end_datetime, tz=tz, dt_format="HH:mm") if slot.end_datetime else "",
                "coach": event.coach_partner_id.name if self._has_field("event.event", "coach_partner_id") and event.coach_partner_id else "",
                "seats_txt": ("%s place(s) disponible(s)" % slot.seats_available) if limited and status == "open" else "",
                "status": status,
                "url": event.website_url or "/event/%s" % event.id,
            })
        return [{"day": day, "items": groups[day]} for day in days]
