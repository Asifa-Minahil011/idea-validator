import time
import urllib.robotparser
from urllib.parse import urlparse

import httpx

ALLOWED = {
    "hacker-news.firebaseio.com",
    "hn.algolia.com",
    "api.github.com",
    "api.producthunt.com",
    "oauth.reddit.com",
    "dev.to",
}
USER_AGENT = "IdeaValidatorBot/0.1 (university project; contact: you@example.com)"
MIN_INTERVAL = {"api.github.com": 1.0}  # seconds between calls, per domain
DEFAULT_INTERVAL = 0.5

_last_call: dict[str, float] = {}
_robots: dict[str, urllib.robotparser.RobotFileParser] = {}


def host(url: str) -> str:
    return urlparse(url).hostname or ""


def is_allowed(url: str) -> bool:
    return host(url) in ALLOWED


async def robots_ok(url: str, client: httpx.AsyncClient) -> bool:
    h = host(url)
    if h not in _robots:
        rp = urllib.robotparser.RobotFileParser()
        try:
            r = await client.get(f"https://{h}/robots.txt", timeout=5)
            rp.parse(r.text.splitlines() if r.status_code == 200 else [])
        except httpx.HTTPError:
            rp.parse([])
        _robots[h] = rp
    return _robots[h].can_fetch(USER_AGENT, url)


def wait_time(url: str) -> float:
    h = host(url)
    interval = MIN_INTERVAL.get(h, DEFAULT_INTERVAL)
    wait = max(0.0, _last_call.get(h, 0) + interval - time.monotonic())
    _last_call[h] = time.monotonic() + wait
    return wait


# Documented public API hosts: robots.txt governs crawlers of web pages, not
# official APIs meant for programmatic use. Rate limits and the User-Agent still apply.
# Any host added to ALLOWED that is NOT in this set gets the robots.txt check.
ROBOTS_EXEMPT = {
    "hacker-news.firebaseio.com",
    "hn.algolia.com",
    "api.github.com",
    "api.producthunt.com",
    "oauth.reddit.com",
    "dev.to",
}


def robots_exempt(url: str) -> bool:
    return host(url) in ROBOTS_EXEMPT


def auth_headers(url: str) -> dict[str, str]:
    """Credentials live only in M5, never in scouts."""
    import os
    if host(url) == "api.github.com" and os.environ.get("GITHUB_TOKEN"):
        return {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
                "Accept": "application/vnd.github+json"}
    return {}
