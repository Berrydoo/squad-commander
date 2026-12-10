import json
import unittest
from datetime import UTC, datetime
from unittest.mock import Mock, patch

from squad_commander.agents.commander import read_board_for_memory
from squad_commander.agents.order_memory import resolve_blue_order


class OrderMemoryTests(unittest.TestCase):
    @patch("squad_commander.agents.order_memory.boto3.client")
    def test_save_scopes_the_event_to_blue_and_the_match(self, client_factory):
        result = resolve_blue_order("memory-id", "match-1", "Hold position")
        self.assertEqual(result, "Hold position")
        request = client_factory.return_value.create_event.call_args.kwargs
        self.assertEqual(
            (request["memoryId"], request["actorId"], request["sessionId"]),
            ("memory-id", "blue", "match-1"),
        )
        self.assertEqual(request["payload"][0]["conversational"]["content"]["text"], "Hold position")

    @patch("squad_commander.agents.order_memory.boto3.client")
    def test_recall_reads_the_latest_order_across_pages(self, client_factory):
        def event(day, text, role="USER"):
            return {
                "eventTimestamp": datetime(2026, 12, day, tzinfo=UTC),
                "payload": [{"conversational": {"role": role, "content": {"text": text}}}],
            }

        paginator = client_factory.return_value.get_paginator.return_value
        paginator.paginate.return_value = [
            {"events": [event(9, "Hold position"), event(11, "Assistant reply", "ASSISTANT")]},
            {"events": [event(10, "Move the Scout")]},
        ]
        self.assertEqual(resolve_blue_order("memory-id", "match-1", None), "Move the Scout")
        paginator.paginate.assert_called_once_with(
            memoryId="memory-id", actorId="blue", sessionId="match-1", includePayloads=True,
        )

        paginator.paginate.return_value = [{"events": []}]
        self.assertIsNone(resolve_blue_order("memory-id", "match-2", None))
        self.assertEqual(paginator.paginate.call_args.kwargs["sessionId"], "match-2")

    def test_read_board_accepts_json_text_or_structured_content(self):
        board = {"match_id": "match-1", "active_squad": "blue", "winner": None}
        for result in (
            {"status": "success", "content": [{"text": json.dumps(board)}]},
            {"status": "success", "content": [], "structuredContent": board},
        ):
            gateway = Mock()
            gateway.call_tool_sync.return_value = result
            self.assertEqual(read_board_for_memory(gateway, "blue"), board)
            self.assertEqual(
                gateway.call_tool_sync.call_args.args[1:],
                ("SquadBoard___read_board", {"squad": "blue"}),
            )
