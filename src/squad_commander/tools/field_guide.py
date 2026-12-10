import os

import boto3
from strands import tool


@tool
def search_field_guide(question: str) -> list[dict[str, str]]:
    """Find relevant passages from the Squad Commander field guide.

    Args:
        question: A question about game rules, unit abilities, or terrain.
    """
    knowledge_base_id = os.environ["SQUAD_COMMANDER_KB_ID"]
    client = boto3.client(
        "bedrock-agent-runtime",
        region_name=os.environ.get("AWS_REGION", "us-east-1"),
    )
    response = client.retrieve(
        knowledgeBaseId=knowledge_base_id,
        retrievalQuery={"text": question},
    )
    return [
        {
            "passage": result["content"]["text"],
            "source": result["location"]["s3Location"]["uri"],
        }
        for result in response["retrievalResults"]
    ]