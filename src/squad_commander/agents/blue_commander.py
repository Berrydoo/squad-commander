
from strands import Agent
from strands.models.bedrock import BedrockModel

from squad_commander.tools.board import read_board, move_blue_unit, end_blue_turn

def main() -> None:
    commander = Agent(
        model=BedrockModel(
            model_id="us.amazon.nova-2-lite-v1:0",
            region_name="us-east-1",
        ),
        tools=[read_board, move_blue_unit, end_blue_turn],
        system_prompt=(
            """You are the Blue commander in Squad Commander.  
               Call read_board before answer questions about the board. 
               Report only what the tool returns. If it returns an error, report it.
            """
        )
    )

    commander(
        "Call read_board. Choose one entry from adjacent_moves and call "
        "move_blue_unit for each unit. If there is no move or the move fails, report "
        "what happened and stop. when it cant move any more units, call end_blue_turn once "
        "using the match_id and revision returned by move_blue_unit. "
        "Report whether the turn passed to Red."
    )

if __name__ == "__main__":
    main()