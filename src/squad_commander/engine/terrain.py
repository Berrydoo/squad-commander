from random import Random


BOARD_SIZE = 8
Square = tuple[int, int]
Board = tuple[tuple[str, ...], ...]
PLAIN_BOARD: Board = (("land",) * BOARD_SIZE,) * BOARD_SIZE
COVER_TERRAIN = frozenset(("hill", "forest"))


def neighbors(row: int, column: int, *, diagonal: bool = False) -> tuple[Square, ...]:
    offsets = ((-1, 0), (1, 0), (0, -1), (0, 1))
    if diagonal:
        offsets += ((-1, -1), (-1, 1), (1, -1), (1, 1))
    return tuple(
        (row + dr, column + dc)
        for dr, dc in offsets
        if 0 <= row + dr < BOARD_SIZE and 0 <= column + dc < BOARD_SIZE
    )


def connected_land(water: set[Square]) -> bool:
    visited = {(0, 0)}
    to_visit = [(0, 0)]
    while to_visit:
        for square in neighbors(*to_visit.pop()):
            if square not in water and square not in visited:
                visited.add(square)
                to_visit.append(square)
    return len(visited) == BOARD_SIZE * BOARD_SIZE - len(water)


def water_cluster(rng: Random, interior: list[Square], water: set[Square]) -> set[Square]:
    adjacent_to_water = {square for tile in water for square in neighbors(*tile)}
    available = set(interior) - water - adjacent_to_water
    anchors = sorted(available)
    rng.shuffle(anchors)
    prefer_three = rng.choice((True, False))
    for anchor in anchors:
        seconds = [square for square in neighbors(*anchor) if square in available]
        rng.shuffle(seconds)
        for second in seconds:
            pair = {anchor, second}
            if prefer_three:
                thirds = sorted(
                    ((set(neighbors(*anchor)) | set(neighbors(*second))) & available) - pair
                )
                rng.shuffle(thirds)
                for third in thirds:
                    cluster = pair | {third}
                    if connected_land(water | cluster):
                        return cluster
            if connected_land(water | pair):
                return pair
    raise RuntimeError("Could not place a water cluster.")


def generate_board(seed: int) -> Board:
    rng = Random(seed)
    interior = [(row, col) for row in range(BOARD_SIZE) for col in range(1, BOARD_SIZE - 1)]
    water: set[Square] = set()
    for _ in range(3):
        water.update(water_cluster(rng, interior, water))

    tiles = dict.fromkeys(water, "water")
    dry_squares = [square for square in interior if square not in water]
    rng.shuffle(dry_squares)
    for terrain, count in (("hill", 6), ("forest", 7), ("mud", 6), ("wet_ground", 6)):
        for _ in range(count):
            tiles[dry_squares.pop()] = terrain

    return tuple(
        tuple(tiles.get((row, col), "land") for col in range(BOARD_SIZE))
        for row in range(BOARD_SIZE)
    )


def terrain_at(board: Board, row: int, column: int, *, muddy: bool = False) -> str:
    terrain = board[row][column]
    if terrain == "wet_ground":
        return "mud" if muddy else "land"
    return terrain
