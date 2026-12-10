"""Report tests reuse the billing test data (catalogue, customers, bill helpers)."""

from tests.apps.sales.conftest import (  # noqa: F401  (fixtures)
    bill_factory,
    cakes,
    egg_puff,
    hotel,
    kg,
    pcs,
    plum_500,
    plum_cake,
    puffs,
    shop,
    tea_cake,
    tea_stall,
    walk_in,
)
