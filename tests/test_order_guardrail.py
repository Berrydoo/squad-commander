import unittest
from unittest.mock import patch

from squad_commander.agents.commander import run_commander
from squad_commander.agents.order_guardrail import order_block_message


@patch.dict("os.environ", {"SQUAD_COMMANDER_GUARDRAIL_ID": "guardrail-id"}, clear=True)
class OrderGuardrailTests(unittest.TestCase):
    @patch("squad_commander.agents.order_guardrail.boto3.client")
    def test_guardrail_receives_only_the_order_as_input(self, client_factory):
        client_factory.return_value.apply_guardrail.return_value = {"action": "NONE"}
        self.assertIsNone(order_block_message("Move the Scout."))
        client_factory.return_value.apply_guardrail.assert_called_once_with(
            guardrailIdentifier="guardrail-id",
            guardrailVersion="DRAFT",
            source="INPUT",
            content=[{"text": {"text": "Move the Scout."}}],
        )

    @patch("squad_commander.agents.commander.get_access_token")
    @patch("squad_commander.agents.commander.resolve_blue_order")
    @patch("squad_commander.agents.commander.Agent")
    @patch("squad_commander.agents.order_guardrail.boto3.client")
    def test_blocked_new_order_stops_before_gateway_memory_and_agent(
        self, client_factory, agent, memory, token,
    ):
        client_factory.return_value.apply_guardrail.return_value = {"action": "GUARDRAIL_INTERVENED"}
        with patch("builtins.print") as output:
            run_commander("blue", "client", "SECRET", order="A blocked order")
        output.assert_called_once_with("Please enter an order for the Squad Commander board game.")
        token.assert_not_called()
        memory.assert_not_called()
        agent.assert_not_called()

    @patch.dict("os.environ", {"SQUAD_COMMANDER_MEMORY_ID": "memory-id"})
    @patch("squad_commander.agents.commander.Agent")
    @patch("squad_commander.agents.commander.resolve_blue_order", return_value="An old order")
    @patch("squad_commander.agents.commander.read_board_for_memory")
    @patch("squad_commander.agents.commander.MCPClient")
    @patch("squad_commander.agents.commander.get_access_token")
    @patch("squad_commander.agents.order_guardrail.boto3.client")
    def test_blocked_recalled_order_stops_before_agent(
        self, client_factory, token, gateway, read_board, memory, agent,
    ):
        read_board.return_value = {"match_id": "match-1", "active_squad": "blue", "winner": None}
        client_factory.return_value.apply_guardrail.return_value = {"action": "GUARDRAIL_INTERVENED"}
        with patch("builtins.print"):
            run_commander("blue", "client", "SECRET")
        memory.assert_called_once_with("memory-id", "match-1", None)
        agent.assert_not_called()
