# SPDX-FileCopyrightText: 2025 bernikr <hi@berni.kr>
#
# SPDX-License-Identifier: MIT

import logging
import os
from operator import itemgetter
from typing import Any

from common.api import api_call
from init import schedule

ARCHIVE_ALBUMS = os.getenv("ARCHIVE_ALBUMS", "").split(",")
DO_NOT_ARCHIVE = os.getenv("DO_NOT_ARCHIVE")

logger = logging.getLogger(__name__)
log = logger.info


def get_album_assets(album_id: str) -> list[dict[str, Any]]:
    assets: list[dict[str, Any]] = []
    cursor: str | None = None
    while True:
        query: dict[str, Any] = {
            "filter": {"albumIds": {"any": [album_id]}, "trashedAt": {"eq": None}},
            "orderBy": {"field": "fileCreatedAt", "direction": "asc"},
            "size": 1000,
        }
        if cursor is not None:
            query["cursor"] = cursor
        response = api_call("POST", "search/metadata", query)
        page = response["assets"]
        assets.extend(page["items"])
        cursor = page.get("nextCursor")
        if not cursor:
            return assets


@schedule(15)  # every 15 minutes
def main() -> None:
    log("Starting archiving")

    do_not_archive: list[str] = []
    if DO_NOT_ARCHIVE:
        album_assets = get_album_assets(DO_NOT_ARCHIVE)
        do_not_archive.extend(map(itemgetter("id"), album_assets))
        log(f"Found {len(do_not_archive)} assets that are safe from archiving")

        to_unarchive = list(map(itemgetter("id"), filter(itemgetter("isArchived"), album_assets)))
        if to_unarchive:
            log(f"Found {len(to_unarchive)} assets that are already archived, but should be safe")
            log("Unarchiving assets...")
            api_call("PUT", "assets", {"ids": to_unarchive, "isArchived": False})

    to_archive: list[str] = []
    for album_id in ARCHIVE_ALBUMS:
        album_assets = get_album_assets(album_id)
        to_archive.extend(map(itemgetter("id"), filter(lambda x: not x["isArchived"], album_assets)))
    to_archive = list(set(to_archive) - set(do_not_archive))
    log(f"Found {len(to_archive)} new assets to archive")
    if to_archive:
        log("Archiving assets...")
        api_call("PUT", "assets", {"ids": to_archive, "isArchived": True})
