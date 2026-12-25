"Country-driven, race-safe creation; names are presentation, codes are identity."

from src.domain.geo import COUNTRIES

from .errors import AccessError
from .spaces import SpaceRow
from .web_access import _managing


class CountrySpaceError(AccessError):
    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


def create(country: str) -> SpaceRow:
    if country not in COUNTRIES:
        raise CountrySpaceError("country_invalid")
    name = COUNTRIES[country]["en"]
    with _managing("create country space") as conn:
        conn.execute("set local lock_timeout='5s'")
        conn.execute("select pg_advisory_xact_lock(104,160)")
        owner = conn.execute(
            "select t.code,t.name from space_countries c join tenants t "
            "on t.code=c.tenant_code where c.country=%s and t.merged_into is null",
            (country,),
        ).fetchone()
        if owner:
            return SpaceRow(str(owner[0]), str(owner[1]), (country,), 0)
        if conn.execute("select 1 from tenants where lower(code)=lower(%s)", (country,)).fetchone():
            raise CountrySpaceError("country_collision")
        conn.execute("insert into tenants(code,name) values(%s,%s)", (country, name))
        conn.execute(
            "insert into space_countries(country,tenant_code) values(%s,%s)", (country, country)
        )
    return SpaceRow(country, name, (country,), 0)
