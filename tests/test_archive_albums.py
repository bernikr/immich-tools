# SPDX-FileCopyrightText: 2025 bernikr <hi@berni.kr>
#
# SPDX-License-Identifier: MIT

import unittest
from typing import Any
from unittest.mock import patch

from scripts import archive_albums


def search_response(items: list[dict[str, Any]], next_cursor: str | None = None) -> dict[str, Any]:
    return {
        "assets": {
            "count": len(items),
            "items": items,
            "nextCursor": next_cursor,
            "nextPage": None,
        },
    }


class GetAlbumAssetsTest(unittest.TestCase):
    @staticmethod
    def test_paginates_with_v4_search_api() -> None:
        calls: list[tuple[str, str, dict[str, Any] | None]] = []

        def fake_api_call(method: str, endpoint: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
            calls.append((method, endpoint, data))
            if data is not None and data.get("cursor") == "page-2":
                return search_response([{"id": "asset-2", "isArchived": True}])
            return search_response(
                [{"id": "asset-1", "isArchived": False}],
                next_cursor="page-2",
            )

        with patch.object(archive_albums, "api_call", fake_api_call):
            assets = archive_albums.get_album_assets("album-id")

        assert assets == [
            {"id": "asset-1", "isArchived": False},
            {"id": "asset-2", "isArchived": True},
        ]
        assert calls[0] == (
            "POST",
            "search/metadata",
            {
                "filter": {"albumIds": {"any": ["album-id"]}, "trashedAt": {"eq": None}},
                "orderBy": {"field": "fileCreatedAt", "direction": "asc"},
                "size": 1000,
            },
        )
        assert calls[1] == (
            "POST",
            "search/metadata",
            {
                "filter": {"albumIds": {"any": ["album-id"]}, "trashedAt": {"eq": None}},
                "orderBy": {"field": "fileCreatedAt", "direction": "asc"},
                "size": 1000,
                "cursor": "page-2",
            },
        )


class MainTest(unittest.TestCase):
    @staticmethod
    def test_keeps_exclusion_and_unarchives_safe_assets() -> None:
        album_assets = {
            "safe-album": [
                {"id": "safe-archived", "isArchived": True},
                {"id": "safe-timeline", "isArchived": False},
            ],
            "archive-album": [
                {"id": "safe-timeline", "isArchived": False},
                {"id": "to-archive", "isArchived": False},
                {"id": "already-archived", "isArchived": True},
                {"id": "safe-archived", "isArchived": False},
            ],
        }
        calls: list[tuple[str, str, dict[str, Any] | None]] = []

        def fake_api_call(method: str, endpoint: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
            calls.append((method, endpoint, data))
            if endpoint == "search/metadata":
                if data is None:
                    msg = "search/metadata called without a body"
                    raise AssertionError(msg)
                album_id = data["filter"]["albumIds"]["any"][0]
                return search_response(album_assets[album_id])
            if method == "PUT" and endpoint == "assets":
                return {}
            msg = f"unexpected API call: {method} {endpoint}"
            raise AssertionError(msg)

        with (
            patch.object(archive_albums, "api_call", fake_api_call),
            patch.object(archive_albums, "ARCHIVE_ALBUMS", ["archive-album"]),
            patch.object(archive_albums, "DO_NOT_ARCHIVE", "safe-album"),
        ):
            archive_albums.main()

        put_calls = [(method, endpoint, data) for method, endpoint, data in calls if method == "PUT"]
        expected_put_calls = 2
        assert len(put_calls) == expected_put_calls
        assert put_calls[0] == (
            "PUT",
            "assets",
            {"ids": ["safe-archived"], "isArchived": False},
        )
        method, endpoint, data = put_calls[1]
        assert (method, endpoint) == ("PUT", "assets")
        if data is None:
            msg = "archive call missing body"
            raise AssertionError(msg)
        assert data["isArchived"] is True
        assert data["ids"] == ["to-archive"]


if __name__ == "__main__":
    unittest.main()
