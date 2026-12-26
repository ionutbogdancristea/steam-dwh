"""Extract data from the public Steam endpoints.

ELT: every function returns the full API response, unchanged, plus how and when it was fetched.
Picking and cleaning fields happens later, in dbt. Nothing is saved here yet.
"""

import time
from datetime import datetime, timezone

import requests

WEB_API = "https://api.steampowered.com"
STORE = "https://store.steampowered.com"

TIMEOUT_SECONDS = 10
MAX_ATTEMPTS = 4


def _get(url, params=None, keep_statuses=()):
    """GET a URL and return the raw response as a record.

    Retries temporary errors with growing pauses (1s, 2s, 4s). Other errors are raised,
    except the status codes in keep_statuses, which are returned like normal responses.
    """
    params = params or {}
    for attempt in range(MAX_ATTEMPTS):
        last_attempt = attempt == MAX_ATTEMPTS - 1
        try:
            response = requests.get(url, params=params, timeout=TIMEOUT_SECONDS)
        except (requests.Timeout, requests.ConnectionError):
            if last_attempt:
                raise
        else:
            temporary_error = response.status_code == 429 or response.status_code >= 500
            if not temporary_error or last_attempt:
                if response.status_code not in keep_statuses:
                    response.raise_for_status()
                return {
                    "url": url,
                    "params": params,
                    "status_code": response.status_code,
                    "fetched_at": datetime.now(timezone.utc).isoformat(),
                    "body": response.json(),
                }
        time.sleep(2**attempt)


def fetch_top_games():
    """Top 100 most played games."""
    return _get(f"{WEB_API}/ISteamChartsService/GetMostPlayedGames/v1/")


def fetch_current_players(appid):
    """Players online right now in one game. Some real games answer 404, so we keep that too."""
    return _get(
        f"{WEB_API}/ISteamUserStats/GetNumberOfCurrentPlayers/v1/",
        {"appid": appid},
        keep_statuses=(404,),
    )


def fetch_prices(appids):
    """Prices for many games in one request."""
    return _get(
        f"{STORE}/api/appdetails",
        {
            "appids": ",".join(str(appid) for appid in appids),
            "cc": "ro",
            "filters": "price_overview",
        },
    )


def main():
    top_games = fetch_top_games()
    # The only field we read here: we need the ids to know what to ask for next.
    appids = [game["appid"] for game in top_games["body"]["response"]["ranks"]]

    records = [top_games, fetch_prices(appids)]
    records += [fetch_current_players(appid) for appid in appids[:10]]

    for record in records:
        body = str(record["body"])
        print(record["status_code"], record["url"].split("/", 3)[3], body[:90])


if __name__ == "__main__":
    main()
