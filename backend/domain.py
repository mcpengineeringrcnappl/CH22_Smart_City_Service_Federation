"""Typed, workspace-preserving smart-city federation over fixed fixtures."""

from pydantic import BaseModel, ConfigDict, ValidationError

from companion.policy import DomainError


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Route(Contract):
    name: str
    approved: bool
    department: str


class CityData(Contract):
    routes: list[Route]
    route_review: str | None = None
    review_state: str | None = None


class CapabilityResult(Contract):
    source: str
    observed_at: str
    tenant: str
    limitation: str = "Fixed synthetic city-service registry; no external department is contacted."


class ServiceFederationResult(CapabilityResult):
    allowed: bool
    summary: str
    route: str
    department: str | None
    caller_context_preserved: bool
    proposed_patch: dict


class PolicyRoutingResult(CapabilityResult):
    allowed: bool
    summary: str
    route: str
    required_scope: str
    scope_present: bool
    department: str | None
    caller_context_preserved: bool


class CatalogueResult(CapabilityResult):
    allowed: bool = True
    summary: str
    registrations: list[Route]


class HealthUsageResult(CapabilityResult):
    allowed: bool = True
    summary: str
    broker_status: str
    approved_service_count: int
    rejected_service_count: int
    usage_records: int


def validated_data(record):
    try:
        return CityData.model_validate(record["data"])
    except (KeyError, ValidationError) as error:
        raise DomainError("invalid_federation_context", "City federation context failed its typed contract.", 502) from error


def selected_route(record, name):
    data = validated_data(record)
    return next((route for route in data.routes if route.name == name and route.approved), None)


def service_federation(record, parameters):
    route_name = parameters.get("route", "public-service")
    route = selected_route(record, route_name)
    allowed = route is not None
    return ServiceFederationResult(
        allowed=allowed,
        summary="Prepared a route preview through the fixed approved-service registry." if allowed else "Route is absent or not approved; no forwarding target was disclosed.",
        route=route_name, department=route.department if route else None,
        caller_context_preserved=True,
        proposed_patch={"route_review": "approved"} if allowed else {},
        source=record["source"], observed_at=record["observed_at"], tenant=record["workspace"])


def policy_based_routing(record, parameters):
    route_name = parameters.get("route", "public-service")
    required_scope = "city.service.read"
    route = selected_route(record, route_name)
    scope_present = parameters.get("scope", required_scope) == required_scope
    allowed = route is not None and scope_present
    return PolicyRoutingResult(
        allowed=allowed,
        summary="Route policy permits this service within the caller's existing workspace and scope." if allowed else "Route policy denied this target or required scope.",
        route=route_name, required_scope=required_scope, scope_present=scope_present,
        department=route.department if allowed else None, caller_context_preserved=True,
        source=record["source"], observed_at=record["observed_at"], tenant=record["workspace"])


def catalogue_aggregation(record, parameters):
    data = validated_data(record)
    registrations = [route for route in data.routes if route.approved]
    return CatalogueResult(summary=f"Aggregated {len(registrations)} approved synthetic service registration(s).",
                          registrations=registrations, source=record["source"],
                          observed_at=record["observed_at"], tenant=record["workspace"])


def health_and_usage_reporting(record, parameters):
    data = validated_data(record)
    approved = sum(route.approved for route in data.routes)
    rejected = len(data.routes) - approved
    return HealthUsageResult(summary="Returned bounded registry health and synthetic aggregate usage counts.",
                             broker_status="ready" if approved else "degraded",
                             approved_service_count=approved, rejected_service_count=rejected,
                             usage_records=len(data.routes), source=record["source"],
                             observed_at=record["observed_at"], tenant=record["workspace"])


CAPABILITIES = {
    "service_federation": (service_federation, ServiceFederationResult),
    "policy_based_routing": (policy_based_routing, PolicyRoutingResult),
    "catalogue_aggregation": (catalogue_aggregation, CatalogueResult),
    "health_and_usage_reporting": (health_and_usage_reporting, HealthUsageResult),
}


def evaluate_capability(record, capability, parameters):
    if capability not in CAPABILITIES:
        raise DomainError("unknown_capability", "Unknown smart-city federation capability.", 404)
    handler, _ = CAPABILITIES[capability]
    output = handler(record, parameters)
    return {"allowed": output.allowed, "summary": output.summary,
            "facts": output.model_dump(mode="json"),
            "proposed_patch": getattr(output, "proposed_patch", {})}


def evaluate(record, parameters):
    return evaluate_capability(record, "service_federation", parameters)
