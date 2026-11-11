"""Chapter 22 domain acceptance checks."""
import copy
import jsonschema
import pytest
from companion.config import PROFILE, domain
from companion.policy import DomainError


def record_fixture():
    return {**copy.deepcopy(PROFILE["records"][0]), "version": 1, "source": "sandbox://fixture", "observed_at": "2026-11-10"}


def test_capabilities_return_typed_federation_results():
    record = record_fixture()
    results = {}
    for descriptor in PROFILE["capabilities"]:
        handler, _ = domain.CAPABILITIES[descriptor["name"]]
        results[descriptor["name"]] = handler(record, descriptor["example_parameters"])
    assert results["service_federation"].allowed
    assert results["service_federation"].caller_context_preserved
    assert results["service_federation"].proposed_patch == {"route_review": "approved"}
    assert results["policy_based_routing"].allowed
    assert len(results["catalogue_aggregation"].registrations) == 1
    assert results["health_and_usage_reporting"].tenant == "workspace-east"
    assert results["health_and_usage_reporting"].rejected_service_count == 1
    assert len({type(result) for result in results.values()}) == len(PROFILE["capabilities"])


def test_unapproved_routes_and_wrong_scope_are_denied():
    record = record_fixture()
    assert not domain.service_federation(record, {"route": "restricted-admin"}).allowed
    denied = domain.policy_based_routing(record, {"route": "public-service", "scope": "city.admin"})
    assert not denied.allowed
    assert denied.department is None
    with pytest.raises(DomainError, match="Unknown smart-city federation"):
        domain.evaluate_capability(record, "unknown_route", {})


def test_approved_route_fields_remain_valid_for_subsequent_reads():
    record = record_fixture()
    record["data"].update({"route_review": "approved", "review_state": "reviewed"})
    result = domain.catalogue_aggregation(record, {})
    assert [route.name for route in result.registrations] == ["public-service"]


def test_capability_schemas_reject_unregistered_routing_inputs():
    for descriptor in PROFILE["capabilities"]:
        jsonschema.validate(descriptor["example_parameters"], descriptor["parameter_schema"])
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate({"workspace_override": "workspace-west"}, descriptor["parameter_schema"])


def test_all_domain_entities_and_capabilities_are_declared():
    assert PROFILE["chapter"] == 22
    assert len(PROFILE["entities"]) >= 4
    assert len(PROFILE["capabilities"]) == 4
    jsonschema.validate(PROFILE["records"][0]["data"], PROFILE["record_schema"])
