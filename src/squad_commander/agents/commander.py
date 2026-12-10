import base64
import json
import os
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from uuid import uuid4

from strands import Agent
from strands.models.bedrock import BedrockModel
from strands.tools.mcp import MCPClient

from squad_commander.agents.order_guardrail import order_block_message
from squad_commander.agents.order_memory import resolve_blue_order
from squad_commander.tools.field_intelligence import ask_field_intelligence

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
            "scope": (
                "squad-commander/read-board "
                "squad-commander/move-unit "
                "squad-commander/end-turn "
                "squad-commander/attack-unit"
            ),
        }).encode(),
        headers={
            "Authorization": f"Basic {credentials}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        method="POST",
    )

    with urlopen(request, timeout=10) as response:
        return json.load(response)["access_token"]

def read_board_for_memory(gateway: MCPClient, squad: str) -> dict:
    result = gateway.call_tool_sync(str(uuid4()), "SquadBoard___read_board", {"squad": squad})
    if result["status"] != "success":
        raise RuntimeError("Could not read the board to identify the memory session.")

    payloads = [result.get("structuredContent")]
    for block in result["content"]:
        if "text" in block:
            try:
                payloads.append(json.loads(block["text"]))
            except json.JSONDecodeError:
                continue
        elif "json" in block:
            payloads.append(block["json"])

    for board in payloads:
        if (
            isinstance(board, dict)
            and isinstance(board.get("match_id"), str)
            and board.get("active_squad") in ("blue", "red")
            and "winner" in board
        ):
            return board
    raise RuntimeError("Board tool did not return a match ID and turn status.")


def run_commander(
    squad: str,
    client_id: str,
    secret_variable: str,
    *,
    order: str | None = None,
) -> None:
    if squad == "blue" and order:
        blocked = order_block_message(order)
        if blocked:
            print(blocked)
            return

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

        match_instruction = ""
        memory_id = os.environ.get("SQUAD_COMMANDER_MEMORY_ID")
        if squad == "blue" and memory_id:
            board = read_board_for_memory(gateway, squad)
            if board["active_squad"] != squad or board["winner"]:
                print(f"Active squad is {board['active_squad']}. Winner: {board['winner'] or 'none'}.")
                return
            match_id = board["match_id"]
            original_order = order
            order = resolve_blue_order(memory_id, match_id, order)
            if order and not original_order:
                blocked = order_block_message(order)
                if blocked:
                    print(f"Recalled order blocked. {blocked}")
                    return
            if order:
                action = "Saved" if original_order else "Recalled"
                print(f"{action} order for match {match_id}: {order}")
            match_instruction = f"Only take actions for match {match_id}. Stop if the match ID changes."

        commander = Agent(
            model=BedrockModel(
                model_id="us.amazon.nova-2-lite-v1:0",
                region_name="us-east-1",
            ),
            tools=[*gateway_tools, ask_field_intelligence],
            system_prompt=(
                f"""You are {squad.title()} Commander. Before taking any action, call
                SquadBoard___read_board with squad set to "{squad}".
                Act only when {squad.title()} is active. Use the latest match_id and revision
                for every action that changes the board. If an action fails, stop
                and report the error. 
                When a question about game rules, unit abilities, or terrain affects your decision, consult ask_field_intelligence before choosing an action.
                """
            )
        )

        commander(f"""
        Read the board for "{squad}". If another squad is active or the match
        has a winner, report the board status and stop.
        {match_instruction}

        Turn objective: {order or "Choose a legal action that improves your squad's position."}
        Follow this objective within the turn rules below.
        
        Play one turn for "{squad}". Make at most one legal move and at most
        one legal attack. Choose a move only from the latest board's legal_moves.
        Each key is a unit_id and its values are allowed [row, column] pairs.
        If legal_moves is empty or missing, skip the move.
        You may attack without moving, or move first to set up an attack.
        Choose an attack only from the latest board's legal_attacks
        list and use the unit_id and target_id from that entry. If the list is
        empty or missing, skip the attack. Call SquadBoard___read_board again
        after a successful move before choosing an attack.

        Use the latest match_id and revision for every action. If the match is
        still in progress after your actions, call SquadTurn___end_turn once.
        Summarize what you did and report which squad is active or who won.
        """)
