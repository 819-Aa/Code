"""Native SDK responses must preserve single-action and error boundaries."""

import json
from types import SimpleNamespace

import pytest

from food_agent_v2.agent.agent_policy import AgentPolicy
from food_agent_v2.agent.graph_orchestrator import (
    LangGraphRecommendationOrchestrator,
    ModelDecisionError,
)
from food_agent_v2.agent.llm_client import LLMClient
from food_agent_v2.core.config import LLMConfig


@pytest.fixture
def sdk_model(monkeypatch):
    config = LLMConfig(
        api_key="test", base_url="https://example.invalid", model_reasoning="test-model"
    )
    monkeypatch.setattr(
        "food_agent_v2.agent.llm_client.load_config",
        lambda: SimpleNamespace(llm=config),
    )

    def make(calls, *, transport_error=None):
        client = LLMClient()

        def create(**kwargs):
            if transport_error is not None:
                raise transport_error
            message = SimpleNamespace(content="", tool_calls=calls)
            return SimpleNamespace(choices=[SimpleNamespace(message=message)], usage=None)

        # Only the external SDK transport is replaced; invoke and parsing are real.
        client._openai = SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=create))
        )
        return LangGraphRecommendationOrchestrator(llm=client)

    return make


def tool_call(arguments, name="read_menu"):
    return SimpleNamespace(id="call-test", function=SimpleNamespace(name=name, arguments=arguments))


def decide(runner):
    return runner._decide_next_action(
        {"observations": [], "execution_context": {}}, AgentPolicy()
    )


@pytest.mark.parametrize("second_arguments", ['{"target":"previous_committed"}', "{bad"])
def test_multiple_native_calls_are_rejected_before_consuming_any_action(
    sdk_model, second_arguments
):
    runner = sdk_model([tool_call('{"target":"current"}'), tool_call(second_arguments)])
    with pytest.raises(ModelDecisionError) as error:
        decide(runner)
    assert error.value.error_code == "MODEL_ACTION_SCHEMA_INVALID"


def test_invalid_native_arguments_are_classified_as_output_json_error(sdk_model):
    with pytest.raises(ModelDecisionError) as error:
        decide(sdk_model([tool_call("{bad")]))
    assert error.value.error_code == "MODEL_OUTPUT_INVALID_JSON"


@pytest.mark.parametrize("arguments", ["[]", '"current"', "null"])
def test_non_object_native_arguments_are_classified_as_schema_error(sdk_model, arguments):
    with pytest.raises(ModelDecisionError) as error:
        decide(sdk_model([tool_call(arguments)]))
    assert error.value.error_code == "MODEL_ACTION_SCHEMA_INVALID"


def test_single_native_call_preserves_arguments_and_evidence(sdk_model):
    arguments = json.dumps(
        {"target": "current", "evidence_refs": ["menu:test"], "summary": "Read menu"}
    )
    action = decide(sdk_model([tool_call(arguments)]))
    assert action.action.value == "read_menu"
    assert action.arguments == {"target": "current"}
    assert action.evidence_refs == ["menu:test"]
    assert action.summary == "Read menu"


def test_transport_timeout_remains_invocation_failure(sdk_model):
    with pytest.raises(ModelDecisionError) as error:
        decide(sdk_model([], transport_error=TimeoutError("provider timeout")))
    assert error.value.error_code == "MODEL_INVOCATION_FAILED"
