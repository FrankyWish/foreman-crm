"""Seed two demo tenants with isolated data so the app is usable immediately."""
from __future__ import annotations

import datetime as dt

from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.models import ApiKey, User
from crm.models import Customer, KnowledgeArticle, Project, Ticket
from tenants.context import use_tenant
from tenants.models import Tenant

TODAY = dt.date.today()

TENANTS = [
    {
        "slug": "acme",
        "name": "Acme Remodeling",
        "plan": "pro",
        "customers": [
            ("Dana Whitfield", "dana@example.com", "+1-555-0101"),
            ("Marcus Lee", "marcus@example.com", "+1-555-0102"),
        ],
        "projects": [
            ("JOB-1042", "Master bathroom remodel", "bath", "in_progress", 18500, 7),
            ("JOB-1051", "Walk-in closet build-out", "closet", "scheduled", 9200, 21),
            ("JOB-1009", "Kitchen cabinet refacing", "kitchen", "completed", 12300, -14),
        ],
        "articles": [
            ("Cabinet & hardware warranty",
             "All cabinetry carries a 5-year limited warranty covering manufacturing "
             "defects in materials and workmanship. Hardware (hinges, slides) is "
             "covered for the lifetime of the original installation. Warranty claims "
             "require the original job reference and photos of the issue.",
             "warranty,cabinet,hardware"),
            ("Rescheduling an installation",
             "Installations can be rescheduled free of charge up to 48 hours before "
             "the scheduled date. Inside 48 hours a small crew-hold fee may apply. "
             "To reschedule, open a ticket with your job reference and preferred dates.",
             "scheduling,reschedule,policy"),
            ("Payment & financing",
             "We accept card, ACH, and offer 12-month 0% financing on projects over "
             "$5,000. A 30% deposit secures your build slot; the balance is due on "
             "completion and final walkthrough.",
             "payment,financing,deposit"),
        ],
    },
    {
        "slug": "brightbuild",
        "name": "BrightBuild Co.",
        "plan": "starter",
        "customers": [
            ("Priya Nair", "priya@example.com", "+1-555-0201"),
        ],
        "projects": [
            ("JOB-7001", "Garage epoxy flooring", "flooring", "scheduled", 4300, 10),
            ("JOB-7002", "Roof gutter replacement", "roofing", "lead", 6100, None),
        ],
        "articles": [
            ("Epoxy floor cure time",
             "Epoxy garage floors are walkable after 24 hours and ready for vehicle "
             "traffic after 72 hours. Avoid water exposure during the first 48 hours.",
             "flooring,epoxy,cure"),
        ],
    },
]


class Command(BaseCommand):
    help = "Create demo tenants, data, and API keys (idempotent)."

    @transaction.atomic
    def handle(self, *args, **options):
        for spec in TENANTS:
            tenant, _ = Tenant.objects.get_or_create(
                slug=spec["slug"],
                defaults={"name": spec["name"], "plan": spec["plan"]},
            )
            with use_tenant(tenant):
                self._seed_tenant(tenant, spec)
            self._ensure_api_key(tenant)
        self._ensure_superuser()
        self.stdout.write(self.style.SUCCESS("Demo data ready."))

    def _seed_tenant(self, tenant, spec):
        customers = {}
        for name, email, phone in spec["customers"]:
            c, _ = Customer.objects.get_or_create(
                email=email, defaults={"name": name, "phone": phone}
            )
            customers[email] = c
        first_customer = next(iter(customers.values()))

        for ref, title, cat, status, value, offset in spec["projects"]:
            sched = TODAY + dt.timedelta(days=offset) if offset is not None else None
            Project.objects.get_or_create(
                reference=ref,
                defaults={
                    "title": title, "category": cat, "status": status,
                    "estimated_value": value, "customer": first_customer,
                    "scheduled_for": sched,
                    "completed_on": sched if status == "completed" else None,
                },
            )

        for title, body, tags in spec["articles"]:
            KnowledgeArticle.objects.get_or_create(
                title=title, defaults={"body": body, "tags": tags}
            )

        if not Ticket.objects.exists():
            Ticket.objects.create(
                subject="Sample: question about deposit", body="Seeded example ticket.",
                customer=first_customer, status="resolved",
            )

    def _ensure_api_key(self, tenant):
        if ApiKey.objects.filter(tenant=tenant).exists():
            return
        _, raw = ApiKey.generate(tenant, name="demo-key")
        self.stdout.write(self.style.WARNING(f"API key for {tenant.slug}: {raw}"))

    def _ensure_superuser(self):
        if not User.objects.filter(is_superuser=True).exists():
            User.objects.create_superuser("admin", "admin@example.com", "admin12345")
            self.stdout.write(self.style.WARNING("Superuser: admin / admin12345"))
