import json
import os
from contextlib import closing

import boto3
from strands import tool


@tool
def ask_field_intelligence(question: str) -> str:
    """Ask the Field Intelligence Agent about Squad Commander rules.

    Args:
        question: A question about game rules, unit abilities, or terrain.
    """
    client = boto3.client("bedrock-agentcore", region_name="us-east-1")
    result = client.invoke_agent_runtime(
        agentRuntimeArn=os.environ["SQUAD_COMMANDER_INTEL_RUNTIME_ARN"],
        qualifier="DEFAULT",
        contentType="application/json",
        accept="application/json",
        payload=json.dumps({"prompt": question}).encode("utf-8"),
    )
    with closing(result["response"]) as body:
        return json.load(body)["answer"]