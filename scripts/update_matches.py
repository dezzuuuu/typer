import json
import os
import urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

DATA_PATH = os.path.join("data", "matches.json")
WARSAW_TZ = ZoneInfo("Europe/Warsaw")


def load_matches():
    if not os.path.exists(DATA_PATH):
        return []
    with open(DATA_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def save_matches(matches):
    os.makedirs(os.path.dirname(DATA_PATH), exist_ok=True)
    with open(DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(matches, f, ensure_ascii=False, indent=2)


def fetch_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "ProAnalizaAI/2.1"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_nhl_matches(date_str):
    url = f"https://api-web.nhle.com/v1/schedule/{date_str}"
    data = fetch_json(url)
    results = []

    for day_block in data.get("gameWeek", []):
        for g in day_block.get("games", []):
            start_utc = g.get("startTimeUTC")
            if not start_utc:
                continue

            dt_warsaw = datetime.fromisoformat(start_utc.replace("Z", "+00:00")).astimezone(WARSAW_TZ)
            match_date = dt_warsaw.strftime("%Y-%m-%d")
            match_time = dt_warsaw.strftime("%H:%M")

            home_team = g["homeTeam"]
            away_team = g["awayTeam"]
            home_name = f"{home_team.get('placeName', {}).get('default', '')} {home_team.get('commonName', {}).get('default', '')}".strip()
            away_name = f"{away_team.get('placeName', {}).get('default', '')} {away_team.get('commonName', {}).get('default', '')}".strip()

            state = g.get("gameState", "FUT")
            if state in ("FINAL", "OFF"):
                status = "FINISHED"
            elif state in ("LIVE", "CRIT"):
                status = "LIVE"
            else:
                status = "UPCOMING"

            home_score = home_team.get("score")
            away_score = away_team.get("score")
            score = f"{home_score}:{away_score}" if home_score is not None and away_score is not None else None

            winner = None
            if status == "FINISHED" and home_score is not None and away_score is not None:
                if home_score > away_score:
                    winner = "home"
                elif away_score > home_score:
                    winner = "away"

            results.append({
                "id": f"nhl-{g['id']}",
                "date": match_date,
                "time": match_time,
                "sport": "NHL",
                "status": status,
                "home": home_name,
                "away": away_name,
                "score": score,
                "winner": winner,
                "factors": {
                    "h2h": "0-0",
                    "injuries": "Brak danych automatycznych",
                    "injuryDelta": 0,
                    "formHome": "",
                    "formAway": "",
                    "statsHome": "Źródło: NHL API",
                    "statsAway": "Źródło: NHL API",
                    "statsEdge": 50,
                    "conditionsEdge": 52,
                    "conditionsNote": "Przewaga własnego lodu"
                }
            })
    return results


def main():
    now_warsaw = datetime.now(WARSAW_TZ)
    today_str = now_warsaw.strftime("%Y-%m-%d")
    tomorrow_str = (now_warsaw + timedelta(days=1)).strftime("%Y-%m-%d")

    existing = load_matches()
    by_id = {m["id"]: m for m in existing}

    # Pobieramy mecze NHL dla dzisiaj i jutra
    yesterday_str = (now_warsaw - timedelta(days=1)).strftime("%Y-%m-%d")
    for d in (yesterday_str, today_str, tomorrow_str):
        try:
            for match in fetch_nhl_matches(d):
                mid = match["id"]
                if mid in by_id:
                    by_id[mid].update({
                        "date": match["date"],
                        "time": match["time"],
                        "status": match["status"],
                        "score": match["score"],
                        "winner": match["winner"],
                    })
                else:
                    by_id[mid] = match
        except Exception as e:
            print(f"Błąd pobierania NHL dla {d}: {e}")

    updated_list = sorted(by_id.values(), key=lambda x: (x["date"], x.get("time", "")), reverse=True)
    save_matches(updated_list)
    print(f"Zaktualizowano bazę: {len(updated_list)} spotkań w {DATA_PATH}")


if __name__ == "__main__":
    main()
