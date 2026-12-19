from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal


@dataclass(frozen=True)
class Margin:
    """Profit on a sale: ``profit`` = sale - cost, ``percent`` of the sale price (gross margin)."""
    profit: Decimal
    percent: Decimal | None

    @property
    def loss(self) -> Decimal:
        """How much below the cost, as a positive amount (0 when there is a profit)."""
        return max(-self.profit, Decimal("0"))


def margin(sale, cost) -> Margin | None:
    """The margin of selling at ``sale`` what cost ``cost``; None when either is unknown."""
    if sale is None or cost is None:
        return None
    sale, cost = Decimal(sale), Decimal(cost)
    profit = (sale - cost).quantize(Decimal("0.01"), ROUND_HALF_UP)
    percent = (profit / sale * 100).quantize(Decimal("0.1"), ROUND_HALF_UP) if sale else None
    return Margin(profit, percent)
