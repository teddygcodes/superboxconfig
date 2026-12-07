"""Error / flag types for the SuperBox engine.

The engine never fabricates a SKU. When a requested configuration falls
outside the merchandised SuperBox envelope it raises
``FactoryAssemblyRequired`` (a structured flag), which callers render as:

    REQUIRES FACTORY-ASSEMBLED neXT — contact ABB
    Reason: <specific reason>
"""

from __future__ import annotations

FACTORY_BANNER = "REQUIRES FACTORY-ASSEMBLED neXT — contact ABB"


class SuperBoxError(Exception):
    """Base class for all engine errors."""


class FactoryAssemblyRequired(SuperBoxError):
    """The config cannot be served by a merchandised SuperBox.

    Raised for every refuse-don't-fabricate case:
      - breaker/rating combo not present in breakers.json
      - 750 kcmil lugs requested
      - 100% rated breaker requested
      - required X-space exceeds the largest SuperBox for that ampacity
    (The ambiguous "fits multiple sizes" case is NOT an error — it is
    returned as a list of options so the caller can present a choice.)
    """

    def __init__(self, reason: str, *, detail: dict | None = None) -> None:
        self.reason = reason
        self.detail = detail or {}
        super().__init__(f"{FACTORY_BANNER} — {reason}")


class CatalogError(SuperBoxError):
    """A data file is missing, malformed, or references a TODO/unfilled cell."""


class InvalidConfiguration(SuperBoxError):
    """The request breaks a printed BuyLog compatibility footnote.

    Unlike FactoryAssemblyRequired this is not an envelope problem: the user
    must change a selection (e.g. a GF-on-main SuperBox needs an XT7 Ekip
    Touch LSIG main, p.11-81 fn4; a RELT kit needs an XT7 with Ekip Touch or
    above, p.11-78 fn4). assemble_bom returns it as status 'error'.
    """

    def __init__(self, reason: str, *, detail: dict | None = None) -> None:
        self.reason = reason
        self.detail = detail or {}
        super().__init__(reason)
