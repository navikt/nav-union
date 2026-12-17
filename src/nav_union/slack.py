import asyncio
import inspect
import os
from collections.abc import Callable
from functools import wraps
from typing import Any

import flyte
import requests
from flyte import TaskEnvironment


def send_slack_message(channel_name: str, message: str) -> None:
    slack_token = os.environ["SLACK_TOKEN"]
    url = "http://slack.com/api/chat.postMessage"
    headers = {"Authorization": f"Bearer {slack_token}", "Content-Type": "application/json"}
    payload = {"channel": f"#{channel_name}", "text": message}

    response = requests.post(url=url, headers=headers, json=payload, timeout=10)
    response.raise_for_status()

    if response.json().get("ok") is not True:
        raise RuntimeError(f"Slack rejected the notification: {response.json().get('error')}")


def _current_domain() -> str:
    try:
        return flyte.current_domain()
    except Exception:
        return "unknown"


def flyte_task(
    task_environment: TaskEnvironment,
    channel_name: str,
    notify_on_failure: bool = True,
    task_name: str | None = None,
    **task_kwargs: Any,
):
    retries = task_kwargs.get("retries", 0)
    if isinstance(retries, flyte.RetryStrategy):
        retries = retries.count

    def is_last_attempt() -> bool:
        return flyte.ctx().attempt_number >= retries

    def decorator(task: Callable[..., Any]):
        display_name = task_name or task.__name__

        def build_message() -> str:
            return f"❌ Feil i {display_name}! Sjekk logger i Union ({_current_domain()}) ❌"

        def notify() -> None:
            try:
                send_slack_message(channel_name=channel_name, message=build_message())
            except Exception:
                flyte.logger.exception("Failed to send Slack failure notification.")

        if inspect.iscoroutinefunction(task):

            @wraps(task)
            async def wrapped(*args, **kwargs):
                try:
                    return await task(*args, **kwargs)
                except Exception:
                    if notify_on_failure and is_last_attempt():
                        await asyncio.to_thread(notify)
                    raise

        else:

            @wraps(task)
            def wrapped(*args, **kwargs):
                try:
                    return task(*args, **kwargs)
                except Exception:
                    if notify_on_failure and is_last_attempt():
                        notify()
                    raise

        return task_environment.task(**task_kwargs)(wrapped)

    return decorator