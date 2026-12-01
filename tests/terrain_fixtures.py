from squad_commander.engine.terrain import PLAIN_BOARD, Board


def board_with(*tiles: tuple[int, int, str]) -> Board:
    board = [list(row) for row in PLAIN_BOARD]
    for row, column, terrain in tiles:
        board[row][column] = terrain
    return tuple(tuple(row) for row in board)
