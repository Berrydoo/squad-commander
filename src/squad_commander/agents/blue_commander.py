import base64
import json
import os
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from strands import Agent
from strands.models.bedrock import BedrockModel
from strands.tools.mcp import MCPClient

from squad_commander.tools.board import read_board, move_blue_unit, end_blue_turn

gateway_url = "https://squad-commander-gw-auth-sephumjnzs.gateway.bedrock-agentcore.us-east-1.amazonaws.com/mcp"

def get_access_token() -> str:
    client_id = "7c5bkac4q709o405kjs04c8fq1"
    client_secret = os.environ["SQUAD_COMMANDER_CLIENT_SECRET"]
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

def main() -> None:

    token = get_access_token()

    with MCPClient(
        url=gateway_url,
        headers={"Authorization": f"Bearer {token}"}
    ) as gateway:
        gateway_tools = gateway.list_tools_sync()
        print([tool.tool_name for tool in gateway_tools])

        commander = Agent(
            model=BedrockModel(
                model_id="us.amazon.nova-2-lite-v1:0",
                region_name="us-east-1",
            ),
            tools=gateway_tools,
            system_prompt=(
                """You are Blue Commander. Read the board before taking any action.
                Act only when Blue is active. Use the latest match_id and revision
                for every action that changes the board. If an action fails, stop
                and report the error.
                """
            )
        )

        commander("""
        Make one legal move for Blue. If it succeeds, end Blue's turn using
        the match_id and revision returned by the move. Report which squad
        is active after the end-turn call.
        """)

if __name__ == "__main__":
    main()