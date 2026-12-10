"""Sample catalogue used by the catalog tests: the shop's own examples.

Puffs:  Egg Puff (PCS, ₹15 / ₹12)
Cakes:  Tea Cake (KG, ₹360 / ₹320), Plum Cake (KG, ₹480 / ₹420),
        Plum Cake 500 g (PCS pack of 0.500 kg Plum Cake, ₹250 / ₹220)
"""

from decimal import Decimal

import pytest

from apps.catalog import services
from apps.catalog.models import Unit


@pytest.fixture
def pcs(db):
    return Unit.objects.get(code="PCS")


@pytest.fixture
def kg(db):
    return Unit.objects.get(code="KG")


@pytest.fixture
def puffs(owner_user):
    return services.create_category(owner_user, name="Puffs")


@pytest.fixture
def cakes(owner_user):
    return services.create_category(owner_user, name="Cakes")


def make_product(actor, **fields):
    """create_product with the shop's defaults; returns only the product."""
    product, _ = services.create_product(actor, **fields)
    return product


@pytest.fixture
def egg_puff(owner_user, puffs, pcs):
    return make_product(
        owner_user,
        name="Egg Puff",
        category=puffs,
        unit=pcs,
        retail_price=Decimal("15.00"),
        wholesale_price=Decimal("12.00"),
    )


@pytest.fixture
def tea_cake(owner_user, cakes, kg):
    return make_product(
        owner_user,
        name="Tea Cake",
        category=cakes,
        unit=kg,
        retail_price=Decimal("360.00"),
        wholesale_price=Decimal("320.00"),
    )


@pytest.fixture
def plum_cake(owner_user, cakes, kg):
    return make_product(
        owner_user,
        name="Plum Cake",
        category=cakes,
        unit=kg,
        retail_price=Decimal("480.00"),
        wholesale_price=Decimal("420.00"),
    )


@pytest.fixture
def plum_500(owner_user, cakes, pcs, plum_cake):
    return make_product(
        owner_user,
        name="Plum Cake 500 g",
        category=cakes,
        unit=pcs,
        retail_price=Decimal("250.00"),
        wholesale_price=Decimal("220.00"),
        pack_of=plum_cake,
        pack_weight=Decimal("0.500"),
    )


@pytest.fixture
def shop(egg_puff, tea_cake, plum_cake, plum_500):
    """The whole sample catalogue."""
    return {
        "egg_puff": egg_puff,
        "tea_cake": tea_cake,
        "plum_cake": plum_cake,
        "plum_500": plum_500,
    }
