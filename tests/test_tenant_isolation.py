"""
The most important tests in the project: prove that the row-level isolation
actually holds, including the fail-closed behaviour when no tenant is set.
"""
from __future__ import annotations

import pytest
from django.core.exceptions import ImproperlyConfigured

from crm.models import Customer, Project
from tenants.context import use_tenant

pytestmark = pytest.mark.django_db


def test_scoped_manager_returns_only_active_tenant(acme, brightbuild):
    with use_tenant(acme):
        assert list(Project.objects.values_list("reference", flat=True)) == ["JOB-1042"]
    with use_tenant(brightbuild):
        assert list(Project.objects.values_list("reference", flat=True)) == ["JOB-7001"]


def test_one_tenant_cannot_see_anothers_rows(acme, brightbuild):
    with use_tenant(brightbuild):
        assert Project.objects.filter(reference="JOB-1042").first() is None
        assert Customer.objects.filter(email="dana@example.com").first() is None


def test_manager_fails_closed_without_tenant(acme):
    # No active tenant => returns nothing rather than leaking all tenants.
    assert Project.objects.count() == 0
    assert Customer.objects.count() == 0


def test_all_tenants_manager_sees_everything(acme, brightbuild):
    assert Project.all_tenants.count() == 2


def test_saving_without_tenant_raises(db):
    with pytest.raises(ImproperlyConfigured):
        Customer(name="Orphan").save()


def test_tenant_is_autostamped_on_create(acme):
    with use_tenant(acme):
        c = Customer.objects.create(name="Stamped", email="s@example.com")
    assert c.tenant_id == acme.id
