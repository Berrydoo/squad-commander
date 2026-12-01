from threading import Lock

from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel


from squad_commander.engine.state import BOARD_SIZE, GameState, initial_state
from squad_commander.engine.movement import move_unit

app = FastAPI()
app.state.game = initial_state()
game_lock = Lock()
WEB_DIR = Path(__file__).resolve().parents[3] / "web"

class MoveRequest(BaseModel):
    unit_id: str
    row: int
    column: int

@app.get("/api/game")
def get_game():
    return game_payload(app.state.game)

@app.get("/")
def index():
    return FileResponse(WEB_DIR / "index.html")

@app.post("/api/moves")
def post_move(move: MoveRequest):
    with game_lock:
        try:
            updated = move_unit(app.state.game, move.unit_id, move.row, move.column)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))    

        app.state.game = updated
    return game_payload(app.state.game)

def game_payload(state: GameState) -> dict:
    return {"board_size": BOARD_SIZE, **asdict(state)}