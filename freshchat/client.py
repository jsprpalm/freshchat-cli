"""Freshchat API client with auth, pagination, and rate limit handling."""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from typing import Any

import httpx
from dotenv import load_dotenv
from rich.console import Console

load_dotenv()

console = Console(stderr=True)


class FreshchatError(Exception):
    """Raised when an API call fails."""

    _FRIENDLY = {
        401: "Authentication failed. Check that FRESHCHAT_TOKEN is valid and not expired.",
        403: "Access denied. Your token may lack permissions for this resource.",
        404: "Resource not found.",
        429: "Rate limit exceeded. Try again in a moment.",
    }

    def __init__(self, status_code: int, message: str):
        self.status_code = status_code
        friendly = self._FRIENDLY.get(status_code)
        if friendly:
            super().__init__(f"{friendly} (HTTP {status_code})")
        else:
            super().__init__(f"API error (HTTP {status_code}): {message}")


class FreshchatClient:
    """Synchronous Freshchat API v2 client."""

    def __init__(
        self,
        base_url: str | None = None,
        token: str | None = None,
    ):
        self.base_url = (base_url or os.environ.get("FRESHCHAT_URL", "")).rstrip("/")
        self.token = token or os.environ.get("FRESHCHAT_TOKEN", "")

        if not self.base_url:
            raise SystemExit(
                "FRESHCHAT_URL not set. Export it or add to .env file."
            )
        if not self.token:
            raise SystemExit(
                "FRESHCHAT_TOKEN not set. Export it or add to .env file."
            )

        self._client = httpx.Client(
            base_url=self.base_url,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Accept": "application/json",
                "Content-Type": "application/json",
            },
            timeout=30.0,
        )

    def _handle_rate_limit(self, response: httpx.Response) -> None:
        """Sleep if we're close to or have hit the rate limit."""
        remaining = response.headers.get("X-RateLimit-Remaining")
        try:
            if remaining is not None and int(remaining) <= 1:
                reset = response.headers.get("X-RateLimitReset", "1")
                wait = max(int(reset), 1)
                console.print(f"[yellow]Rate limit near, waiting {wait}s...[/yellow]")
                time.sleep(wait)
        except ValueError:
            pass  # Non-numeric header, skip

    def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        """Make an API request with rate limit handling."""
        try:
            response = self._client.request(method, path, **kwargs)
        except httpx.ConnectError:
            raise FreshchatError(0, f"Could not connect to {self.base_url}. Check FRESHCHAT_URL.")
        except httpx.TimeoutException:
            raise FreshchatError(0, f"Request timed out ({self.base_url}{path}).")

        if response.status_code == 429:
            reset = response.headers.get("X-RateLimitReset", "5")
            try:
                wait = max(int(reset), 1)
            except ValueError:
                wait = 5
            console.print(f"[yellow]Rate limited, waiting {wait}s...[/yellow]")
            time.sleep(wait)
            try:
                response = self._client.request(method, path, **kwargs)
            except (httpx.ConnectError, httpx.TimeoutException):
                raise FreshchatError(429, "Rate limited and retry also failed.")

        self._handle_rate_limit(response)

        if response.status_code >= 400:
            raise FreshchatError(response.status_code, response.text)

        return response

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        """GET request, return parsed JSON."""
        return self._request("GET", path, params=params).json()

    def post(self, path: str, json: dict[str, Any] | None = None) -> Any:
        """POST request, return parsed JSON."""
        return self._request("POST", path, json=json).json()

    def get_paginated(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        items_key: str | None = None,
        max_pages: int | None = None,
        on_page: Callable[[int, int, int], None] | None = None,
    ) -> list[Any]:
        """Fetch all pages from a paginated endpoint.

        Args:
            path: API path
            params: Query params (page/items_per_page will be managed)
            items_key: Key in response containing the items list.
                       If None, auto-detected from response.
            max_pages: Stop after this many pages (None = all)
            on_page: Callback(current_page, total_pages, items_on_page)
                     called after each page is fetched.
        """
        params = dict(params or {})
        params.setdefault("items_per_page", 50)
        params.setdefault("page", 1)

        all_items: list[Any] = []
        pages_fetched = 0

        while True:
            data = self.get(path, params=params)

            # Auto-detect items key from response
            if items_key:
                items = data.get(items_key, [])
            else:
                # Find the list in the response (skip pagination/links keys)
                items = []
                for key, value in data.items():
                    if key not in ("pagination", "links", "link") and isinstance(
                        value, list
                    ):
                        items = value
                        break

            all_items.extend(items)
            pages_fetched += 1

            # Check pagination info
            pagination = data.get("pagination", {})
            total_pages = pagination.get("total_pages", 1)
            current_page = pagination.get("current_page", params["page"])

            if on_page:
                on_page(current_page, total_pages, len(items))

            if max_pages and pages_fetched >= max_pages:
                break

            if current_page >= total_pages:
                break

            params["page"] = current_page + 1

        return all_items

    def get_messages_paginated(
        self,
        conversation_id: str,
        max_pages: int | None = None,
    ) -> list[Any]:
        """Fetch all messages for a conversation.

        Messages endpoint uses a different pagination style with link.href.
        """
        path = f"/v2/conversations/{conversation_id}/messages"
        params: dict[str, Any] = {"items_per_page": 50, "page": 1}

        all_messages: list[Any] = []
        pages_fetched = 0

        while True:
            data = self.get(path, params=params)
            messages = data.get("messages", [])
            all_messages.extend(messages)
            pages_fetched += 1

            if max_pages and pages_fetched >= max_pages:
                break

            # No more messages if we got fewer than requested
            if len(messages) < params["items_per_page"]:
                break

            # Messages use link.href for next page
            link = data.get("link", {})
            next_href = link.get("href")
            if not next_href:
                break

            params["page"] = params["page"] + 1

        return all_messages

    # ── Convenience methods ──────────────────────────────────────────

    def get_users(
        self,
        on_page: Callable[[int, int, int], None] | None = None,
        **filters: Any,
    ) -> list[Any]:
        return self.get_paginated("/v2/users", params=filters, on_page=on_page)

    def get_user(self, user_id: str) -> Any:
        return self.get(f"/v2/users/{user_id}")

    def get_user_conversations(self, user_id: str) -> list[Any]:
        data = self.get(f"/v2/users/{user_id}/conversations")
        return data if isinstance(data, list) else data.get("conversations", [])

    def get_conversation(self, conversation_id: str) -> Any:
        return self.get(f"/v2/conversations/{conversation_id}")

    def get_messages(
        self, conversation_id: str, max_pages: int | None = None
    ) -> list[Any]:
        return self.get_messages_paginated(conversation_id, max_pages=max_pages)

    def get_agents(self, **filters: Any) -> list[Any]:
        return self.get_paginated("/v2/agents", params=filters)

    def get_agent(self, agent_id: str) -> Any:
        return self.get(f"/v2/agents/{agent_id}")

    def get_groups(self) -> list[Any]:
        return self.get_paginated("/v2/groups")

    def get_channels(self, locale: str | None = None) -> list[Any]:
        params = {}
        if locale:
            params["locale"] = locale
        return self.get_paginated("/v2/channels", params=params)

    def get_account(self) -> Any:
        return self.get("/v2/accounts/configuration")
