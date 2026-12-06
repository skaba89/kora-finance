from dataclasses import replace
from datetime import date
from uuid import UUID

from kora.tenancy.licenses import LicenseKind, LicensePeriod, LicenseStatus
from kora.tenancy.modules import Module, resolve_modules
from kora.tenancy.offers import OfferVersion


def test_offer_downgrade_preserves_history_and_module_configuration() -> None:
    before = resolve_modules({})
    original = OfferVersion(
        code="gestion", version=1, modules=frozenset({Module.SALES, Module.PURCHASES})
    )
    downgrade = replace(original, version=2, modules=frozenset({Module.SALES}))
    license_period = LicensePeriod(
        tenant_id=UUID(int=1),
        offer_code=original.code,
        offer_version=original.version,
        kind=LicenseKind.PAID,
        starts_on=date(2026, 12, 1),
        ends_on=date(2027, 1, 1),
    )
    renewed = replace(
        license_period,
        offer_version=downgrade.version,
        starts_on=license_period.ends_on,
        ends_on=date(2027, 2, 1),
    )
    assert license_period.offer_version == 1
    assert renewed.offer_version == 2
    assert Module.PURCHASES in original.modules
    assert Module.PURCHASES not in downgrade.modules
    assert license_period.status_on(renewed.starts_on) == LicenseStatus.EXPIRED
    assert renewed.status_on(renewed.starts_on) == LicenseStatus.ACTIVE
    assert resolve_modules({}) == before
