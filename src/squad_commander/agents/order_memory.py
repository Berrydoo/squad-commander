from datetime import UTC, datetime

import boto3


def resolve_blue_order(memory_id: str, match_id: str, new_order: str | None) -> str | None:
    """Save a new Blue order or recall the most recent one for this match."""
    client = boto3.client("bedrock-agentcore", region_name="us-east-1")
    event_scope = {"memoryId": memory_id, "actorId": "blue", "sessionId": match_id}
    if new_order:
        client.create_event(
            **event_scope,
            eventTimestamp=datetime.now(UTC),
            payload=[{"conversational": {"role": "USER", "content": {"text": new_order}}}],
        )
        return new_order

    pages = client.get_paginator("list_events").paginate(**event_scope, includePayloads=True)
    orders = (
        (event["eventTimestamp"], message["content"]["text"])
        for page in pages
        for event in page["events"]
        for payload in event.get("payload", ())
        if (message := payload.get("conversational")) and message.get("role") == "USER"
    )
    latest = max(orders, key=lambda order: order[0], default=None)
    return latest[1] if latest else None
