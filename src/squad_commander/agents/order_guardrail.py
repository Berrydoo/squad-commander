import os

import boto3


def order_block_message(order: str) -> str | None:
    """Return a message when the configured Bedrock guardrail intervenes."""
    guardrail_id = os.environ.get("SQUAD_COMMANDER_GUARDRAIL_ID")
    if not guardrail_id:
        return None

    client = boto3.client("bedrock-runtime", region_name="us-east-1")
    result = client.apply_guardrail(
        guardrailIdentifier=guardrail_id,
        guardrailVersion=os.environ.get("SQUAD_COMMANDER_GUARDRAIL_VERSION", "DRAFT"),
        source="INPUT",
        content=[{"text": {"text": order}}],
    )
    if result["action"] == "NONE":
        return None
    if result["action"] == "GUARDRAIL_INTERVENED":
        return "Please enter an order for the Squad Commander board game."
    raise RuntimeError("Bedrock Guardrails returned an unexpected action.")
