import asyncio
from unittest.mock import Mock

import flyte
import pytest
import requests

from nav_union import slack

EXPECTED_MESSAGE = "❌ Feil i failing_task! Sjekk logger i Union (development) ❌"


@pytest.fixture(autouse=True)
def domain(monkeypatch):
    monkeypatch.setattr(slack.flyte, "current_domain", lambda: "development")


@pytest.fixture
def task_environment():
    # Register the wrapper without invoking Flyte's execution machinery.
    return Mock(task=Mock(side_effect=lambda **task_kwargs: lambda task: task))


@pytest.fixture
def notify(monkeypatch):
    notify = Mock()
    monkeypatch.setattr(slack, "send_slack_message", notify)
    return notify


def test_success_returns_result_without_notifying(task_environment, notify):
    def task():
        """An example task."""
        return 42

    wrapped = slack.flyte_task(task_environment, "alerts")(task)

    assert wrapped.__name__ == task.__name__
    assert wrapped.__doc__ == task.__doc__
    assert wrapped() == 42
    notify.assert_not_called()


@pytest.mark.parametrize("notify_on_failure", [True, False])
def test_failure_respects_notification_setting(task_environment, notify, notify_on_failure):
    @slack.flyte_task(task_environment, "alerts", notify_on_failure=notify_on_failure)
    def failing_task():
        raise ValueError("task failed")

    with pytest.raises(ValueError, match="task failed"):
        failing_task()

    if notify_on_failure:
        notify.assert_called_once_with(channel_name="alerts", message=EXPECTED_MESSAGE)
    else:
        notify.assert_not_called()


def test_async_failure_notifies_and_reraises(task_environment, notify):
    @slack.flyte_task(task_environment, "alerts")
    async def failing_task(value):
        raise ValueError(f"task failed with {value}")

    with pytest.raises(ValueError, match="task failed with 42"):
        asyncio.run(failing_task(42))

    notify.assert_called_once_with(channel_name="alerts", message=EXPECTED_MESSAGE)


def test_forwards_task_kwargs_to_environment(task_environment, notify):
    @slack.flyte_task(task_environment, "alerts", retries=3)
    def task():
        return None

    task_environment.task.assert_called_once_with(retries=3)


@pytest.mark.parametrize("retries", [2, flyte.RetryStrategy(count=2)])
@pytest.mark.parametrize(("attempt", "should_notify"), [("0", False), ("1", False), ("2", True)])
def test_notifies_only_on_last_attempt(
    task_environment, notify, monkeypatch, retries, attempt, should_notify
):
    monkeypatch.setenv("FLYTE_ATTEMPT_NUMBER", attempt)

    @slack.flyte_task(task_environment, "alerts", retries=retries)
    def failing_task():
        raise ValueError("task failed")

    with pytest.raises(ValueError, match="task failed"):
        failing_task()

    assert notify.called is should_notify


def test_slack_failure_does_not_hide_task_error(task_environment, notify):
    notify.side_effect = requests.HTTPError("slack down")

    @slack.flyte_task(task_environment, "alerts")
    def failing_task():
        raise ValueError("task failed")

    with pytest.raises(ValueError, match="task failed"):
        failing_task()


def test_send_slack_message_uses_token_and_payload(monkeypatch):
    monkeypatch.setenv("SLACK_TOKEN", "test-token")
    post = Mock()
    post.return_value.json.return_value = {"ok": True}
    monkeypatch.setattr(slack.requests, "post", post)

    slack.send_slack_message("alerts", "Something happened")

    assert post.call_args.kwargs["headers"] == {
        "Authorization": "Bearer test-token",
        "Content-Type": "application/json",
    }
    assert post.call_args.kwargs["json"] == {"channel": "#alerts", "text": "Something happened"}


def test_send_slack_message_raises_when_slack_rejects(monkeypatch):
    monkeypatch.setenv("SLACK_TOKEN", "test-token")
    post = Mock()
    post.return_value.json.return_value = {"ok": False, "error": "channel_not_found"}
    monkeypatch.setattr(slack.requests, "post", post)

    with pytest.raises(RuntimeError, match="channel_not_found"):
        slack.send_slack_message("alerts", "Something happened")