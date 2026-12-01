
import json
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from strands import tool

@tool
def read_board() -> dict:
    """Read the current board visible to Blue during Blue's turn."""
    try:
        with urlopen("http://127.0.0.1:8000/api/game", timeout=5) as response:
            board = json.load(response)
    except HTTPError as e:
        return {"error": f"HTTP error occurred: {e}"}
    except Exception as e:
        return {"error": f"An error occurred: {e}"}

    if board["active_squad"] != "blue":
        return {"error": "It's not Blue's turn."}

    board["adjacent_moves"] = adjacent_moves(board)
    return board


@tool
def move_blue_unit(
    unit_id: str, row: int, column: int, match_id: str, revision: int
) -> dict:
    """Move a Blue unit to a zero-based row and column.

    Use the match ID and revision returned by the most recent read_board call.
    """
    if not unit_id.startswith("blue-"):
        return {"error": "The Blue commander can only move Blue units."}

    request = Request(
        "http://127.0.0.1:8000/api/moves",
        data=json.dumps({
            "unit_id": unit_id,
            "row": row,
            "column": column,
            "match_id": match_id,
            "revision": revision,
        }).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urlopen(request, timeout=5) as response:
            return json.load(response)
    except HTTPError as error:
        return {"error": json.load(error)["detail"], "status": error.code}

def adjacent_moves(board: dict) -> list[dict]:
    if board["winner"]:
        return []

    size = board["board_size"]
    occupied = {(unit["row"], unit["column"]) for unit in board["units"]}
    acted = set(board["acted_units"])
    moves = []

    for unit in board["units"]:
        if unit["squad"] != "blue" or unit["unit_id"] in acted:
            continue

        for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            row = unit["row"] + dr
            column = unit["column"] + dc
            if (
                0 <= row < size and 0 <= column < size
                and board["visibility"][row][column]
                and board["terrain"][row][column] not in ("water", "mud")
                and (row, column) not in occupied
            ):
                moves.append({"unit_id": unit["unit_id"], "row": row, "column": column})

    return moves

@tool
def end_blue_turn(match_id: str, revision: int) -> dict:
    """End Blue's turn using the match ID and revision returned by a successful move."""
    board = read_board()
    if "error" in board:
        return board

    if board["match_id"] != match_id or board["revision"] != revision:
        return {"error": "The board changed before Blue could end its turn."}

    request = Request(
        "http://127.0.0.1:8000/api/turns/end",
        data=json.dumps({"match_id": match_id, "revision": revision}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urlopen(request, timeout=5) as response:
            return json.load(response)
    except HTTPError as error:
        return {"error": json.load(error)["detail"], "status": error.code}