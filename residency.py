from dataclasses import dataclass
from typing import Literal


Region = Literal["eu", "global"]


@dataclass(frozen=True)
class ResidencyPolicy:
    tenant_region: dict[str, Region]
    endpoints: dict[Region, str]


POLICY = ResidencyPolicy(
    tenant_region={"tenant_eu": "eu", "tenant_a": "global", "tenant_b": "global"},
    endpoints={"eu": "https://eu.example.invalid/model", "global": "https://global.example.invalid/model"},
)


def route(tenant_id: str) -> tuple[Region, str]:
    region = POLICY.tenant_region.get(tenant_id, "global")
    return region, POLICY.endpoints[region]
