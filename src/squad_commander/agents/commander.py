import base64
import json
import os
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from strands import Agent
from strands.models.bedrock import BedrockModel
from strands.tools.mcp import MCPClient

gateway_url = "https://squad-commander-gw-auth-sephumjnzs.gateway.bedrock-agentcore.us-east-1.amazonaws.com/mcp"

def get_access_token(client_id: str, secret_variable: str) -> str:
    client_secret = os.environ[secret_variable]
    credentials = base64.b64encode(
        f"{client_id}:{client_secret}".encode()
    ).decode()

    request = Request(
        "https://us-east-1jyy4bxoaj.auth.us-east-1.amazoncognito.com/oauth2/token",
        data=urlencode({
            "grant_type": "client_credentials",
            "scope": "squad-commander/read-board squad-commander/move-unit squad-commander/end-turn",
        }).encode(),
        headers={
            "Authorization": f"Basic {credentials}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        method="POST",
    )

    with urlopen(request, timeout=10) as response:
        return json.load(response)["access_token"]

def run_commander(squad: str, client_id: str, secret_variable: str) -> None:
    token = get_access_token(client_id, secret_variable)

    with MCPClient(
        url=gateway_url,
        headers={"Authorization": f"Bearer {token}"}
    ) as gateway:
        gateway_tools = [
            tool for tool in gateway.list_tools_sync()
            if tool.tool_name not in (
                "Board___read_board",
                "Move___move_blue_unit",
                "Turn___end_blue_turn",
            )
        ]
        print([tool.tool_name for tool in gateway_tools])

        commander = Agent(
            model=BedrockModel(
                model_id="us.amazon.nova-2-lite-v1:0",
                region_name="us-east-1",
            ),
            tools=gateway_tools,
            system_prompt=(
                f"""You are {squad.title()} Commander. Before taking any action, call
                SquadBoard___read_board with squad set to "{squad}".
                Act only when {squad.title()} is active. Use the latest match_id and revision
                for every action that changes the board. If an action fails, stop
                and report the error.
                """
            )
        )

        commander(f"""
        Make one legal move with SquadMove___move_unit and squad set to "{squad}".
        If it succeeds, call SquadTurn___end_turn with squad set to "{squad}"
        and the match_id and revision returned by the move.
        Report which squad is active after the end-turn call.
        """)
