import json
import os
import unittest
from importlib import import_module
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch

with (
    patch.dict(os.environ, {}, clear=True),
    patch("boto3.client"),
):
    handler = import_module("handler")


class HandlerTests(unittest.TestCase):
    def test_create_feed_file_key_removes_dots_from_domain(self):
        self.assertEqual(
            handler.create_feed_file_key("https://feeds.example.com/news.xml"),
            "feedsexamplecom.json",
        )

    def test_create_text_formats_title_and_link(self):
        self.assertEqual(
            handler.create_text({"title": "Latest news", "link": "https://example.com/news"}),
            "Title: Latest news\nLink: https://example.com/news\n",
        )

    def test_get_old_entries_decodes_stored_json(self):
        body = BytesIO(json.dumps({"entries": [{"id": "entry-1"}]}).encode("utf-8"))
        with patch.object(handler.s3, "get_object", return_value={"Body": body}) as get_object:
            result = handler.get_old_entries("examplecom.json")

        self.assertEqual(result, [{"id": "entry-1"}])
        get_object.assert_called_once_with(
            Bucket=handler.BUCKET,
            Key="examplecom.json",
            ExpectedBucketOwner=handler.ACCOUNT_ID,
        )

    def test_process_feed_initializes_store_without_notification(self):
        entries = [{"id": "entry-1", "title": "First", "link": "https://example.com/1"}]
        with (
            patch.object(
                handler.feedparser,
                "parse",
                return_value=SimpleNamespace(entries=entries),
            ),
            patch.object(handler, "get_old_entries", return_value=[]),
            patch.object(handler, "update_old_entries") as update_old_entries,
            patch.object(handler, "send_notification") as send_notification,
            patch.object(handler, "LOCAL", False),
        ):
            handler.process_feed("https://example.com/feed")

        update_old_entries.assert_called_once_with(entries, "examplecom.json")
        send_notification.assert_not_called()

    def test_process_feed_notifies_only_entries_not_previously_stored(self):
        old_entries = [{"id": "entry-1"}]
        entries = [
            {"id": "entry-1", "title": "Old", "link": "https://example.com/1"},
            {"id": "entry-2", "title": "New", "link": "https://example.com/2"},
        ]
        with (
            patch.object(
                handler.feedparser,
                "parse",
                return_value=SimpleNamespace(entries=entries),
            ),
            patch.object(handler, "get_old_entries", return_value=old_entries),
            patch.object(handler, "update_old_entries") as update_old_entries,
            patch.object(handler, "send_notification") as send_notification,
            patch.object(handler, "LOCAL", False),
        ):
            handler.process_feed("https://example.com/feed")

        update_old_entries.assert_called_once_with(entries, "examplecom.json")
        send_notification.assert_called_once_with("Title: New\nLink: https://example.com/2\n")

    def test_process_feed_does_not_notify_when_no_entries_are_new(self):
        entries = [{"id": "entry-1", "title": "Existing", "link": "https://example.com/1"}]
        with (
            patch.object(
                handler.feedparser,
                "parse",
                return_value=SimpleNamespace(entries=entries),
            ),
            patch.object(handler, "get_old_entries", return_value=entries),
            patch.object(handler, "update_old_entries"),
            patch.object(handler, "send_notification") as send_notification,
            patch.object(handler, "LOCAL", False),
        ):
            handler.process_feed("https://example.com/feed")

        send_notification.assert_not_called()


if __name__ == "__main__":
    unittest.main()
