import argparse

from squad_commander.agents.commander import run_commander


def main() -> None:
    parser = argparse.ArgumentParser(description="Play a turn as Blue Commander.")
    parser.add_argument(
        "--order",
        help="Set a Blue objective. With Memory enabled, save it for the current match.",
    )
    args = parser.parse_args()

    run_commander(
        "blue",
        "7c5bkac4q709o405kjs04c8fq1",
        "SQUAD_COMMANDER_CLIENT_SECRET",
        order=args.order,
    )


if __name__ == "__main__":
    main()
