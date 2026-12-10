from squad_commander.agents.commander import run_commander


def main() -> None:
    run_commander("red", "h85lkvsho98dhj0cnuevghu0", "SQUAD_COMMANDER_RED_CLIENT_SECRET", 
        order=(
            "Hold the approaches to Red's starting side. Prefer hills or forests "
            "when repositioning, and take a legal attack if it helps you hold that position."
        )
    )

if __name__ == "__main__":
    main()
