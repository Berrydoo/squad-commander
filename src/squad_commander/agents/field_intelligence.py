from bedrock_agentcore.runtime import BedrockAgentCoreApp

from strands import Agent
from strands.models.bedrock import BedrockModel

from squad_commander.tools.field_guide import search_field_guide

app = BedrockAgentCoreApp()


@app.entrypoint
def invoke(payload):
    question = payload.get("prompt")
    if not isinstance(question, str) or not question.strip():
        return {"error": "Provide a non-empty prompt."}

    agent = Agent(
        model=BedrockModel(
            model_id="us.amazon.nova-2-lite-v1:0",
            region_name="us-east-1",
        ),
        tools=[search_field_guide],
        system_prompt=(
            "You are the Field Intelligence Agent for the Squad Commander board game. "
            "Call search_field_guide before answering. Base your answer on the "
            "returned passages and include the source URI. If the passages do not "
            "answer the question, say the guide does not cover it."
        ),
    )
    return {"answer": str(agent(question))}


if __name__ == "__main__":
    app.run()