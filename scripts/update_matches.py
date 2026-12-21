import json
import os
import urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

DATA_PATH = os.path.join("data", "matches.json")
WARSAW_TZ = ZoneInfo("Europe/Warsaw")


def fetch_json(url, extra_headers=None):
    headers = {"User-Agent": "ProAnalizaAI/2.4"}
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def load_matches():
    if not os.path.exists(DATA_PATH):
        return []
    with open(DATA_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def save_matches(matches):
    os.makedirs(os.path.dirname(DATA_PATH), exist_ok=True)
    with open(DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(matches, f, ensure_ascii=False, indent=2)


def get_standings_map():
    """Pobiera aktualną tabelę NHL i mapuje statystyki po skrócie drużyny (np. TOR, EDM)."""
    data = fetch_json("https://api-web.nhle.com/v1/standings/now")
    teams = {}
    for row in data.get("standings", []):
        abbrev = row.get("teamAbbrev", {}).get("default")
        if not abbrev:
            continue
        gp = max(1, row.get("gamesPlayed", 1))
        gf = row.get("goalFor", 0)
        ga = row.get("goalAgainst", 0)
        pt_pct = row.get("pointPctg", 0.5)
        l10_w = row.get("l10Wins", 0)
        l10_l = row.get("l10Losses", 0)
        l10_ot = row.get("l10OtLosses", 0)
        streak_code = row.get("streakCode", "")
        streak_count = row.get("streakCount", 0)

        # Przybliżona seria 5 meczów do wizualizacji (Z/P)
        wins_5 = round((l10_w / max(1, l10_w + l10_l + l10_ot)) * 5)
        form_tokens = ["Z"] * wins_5 + ["P"] * (5 - wins_5)

        teams[abbrev] = {
            "gp": gp,
            "gf_pg": round(gf / gp, 2),
            "ga_pg": round(ga / gp, 2),
            "pt_pct": pt_pct,
            "l10": f"{l10_w}-{l10_l}-{l10_ot}",
            "streak": f"{streak_code}{streak_count}" if streak_code else "—",
            "form5": ",".join(form_tokens),
        }
    return teams


def build_factors(home_abbrev, away_abbrev, standings):
    h = standings.get(home_abbrev)
    a = standings.get(away_abbrev)

    if not h or not a:
        return {
            "h2h": "brak danych",
            "injuries": "Brak automatycznego raportu kontuzji",
            "injuryDelta": 0,
            "formHome": "",
            "formAway": "",
            "statsHome": "Brak danych z tabeli",
            "statsAway": "Brak danych z tabeli",
            "statsEdge": 50,
            "conditionsEdge": 54,
            "conditionsNote": "Przewaga własnego lodu",
        }

    # Przewaga statystyczna na bazie % punktów i różnicy goli na mecz
    diff_pct = (h["pt_pct"] - a["pt_pct"]) * 100
    diff_goals = ((h["gf_pg"] - h["ga_pg"]) - (a["gf_pg"] - a["ga_pg"])) * 10
    stats_edge = int(max(20, min(80, round(50 + diff_pct * 0.6 + diff_goals * 0.8))))

    return {
        "h2h": f"L10: {h['l10']} vs {a['l10']}",
        "injuries": "Brak automatycznego raportu (uzupełnij ręcznie w razie absencji)",
        "injuryDelta": 0,
        "formHome": h["form5"],
        "formAway": a["form5"],
        "statsHome": f"Gole/mecz: {h['gf_pg']} | Stracone: {h['ga_pg']} | Seria: {h['streak']}",
        "statsAway": f"Gole/mecz: {a['gf_pg']} | Stracone: {a['ga_pg']} | Seria: {a['streak']}",
        "statsEdge": stats_edge,
        "conditionsEdge": 54,
        "conditionsNote": "Przewaga własnego lodu (gospodarz)",
    }


def fetch_nhl_matches_for_date(date_str, standings):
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
            home_abbrev = home_team.get("abbrev", "")
            away_abbrev = away_team.get("abbrev", "")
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
                "factors": build_factors(home_abbrev, away_abbrev, standings),
            })
    return results


def fetch_tennis_matches():
    """Pobiera mecze tenisa (na żywo i nadchodzące) z Live Tennis API."""
    api_key = os.environ.get("TENNIS_API_KEY")
    if not api_key:
        print("Brak TENNIS_API_KEY — pomijam pobieranie tenisa.")
        return []

    headers = {"Authorization": f"Bearer {api_key}"}
    endpoints = [
        ("https://api.livetennisapi.com/api/public/v1/matches?status=live&limit=20", "LIVE"),
        ("https://api.livetennisapi.com/api/public/v1/matches?status=upcoming&limit=20", "UPCOMING"),
    ]

    results = []
    seen_ids = set()

    for url, fallback_status in endpoints:
        try:
            data = fetch_json(url, extra_headers=headers)
        except Exception as e:
            print(f"Błąd pobierania tenisa ({fallback_status}): {e}")
            continue

        raw_items = data if isinstance(data, list) else data.get("matches", data.get("data", []))
        for g in raw_items:
            raw_id = g.get("id")
            home_raw = g.get("home_player") or g.get("player1") or g.get("home") or "Zawodnik A"
            away_raw = g.get("away_player") or g.get("player2") or g.get("away") or "Zawodnik B"

            home = home_raw.get("name", "Zawodnik A") if isinstance(home_raw, dict) else str(home_raw)
            away = away_raw.get("name", "Zawodnik B") if isinstance(away_raw, dict) else str(away_raw)

            start_raw = g.get("start_time") or g.get("scheduled_at") or g.get("date") or datetime.now(WARSAW_TZ).isoformat()
            try:
                dt_warsaw = datetime.fromisoformat(str(start_raw).replace("Z", "+00:00")).astimezone(WARSAW_TZ)
                match_date = dt_warsaw.strftime("%Y-%m-%d")
                match_time = dt_warsaw.strftime("%H:%M")
            except Exception:
                match_date = datetime.now(WARSAW_TZ).strftime("%Y-%m-%d")
                match_time = ""

            mid = f"tennis-{raw_id}" if raw_id else f"tennis-{match_date}-{home}-{away}"
            if mid in seen_ids:
                continue
            seen_ids.add(mid)

            raw_status = str(g.get("status", fallback_status)).lower()
            if raw_status in ("completed", "finished", "ended"):
                status = "FINISHED"
            elif raw_status in ("live", "in_progress"):
                status = "LIVE"
            else:
                status = "UPCOMING"

            winner_raw = g.get("winner")
            winner = "home" if winner_raw in (1, "home", home) else ("away" if winner_raw in (2, "away", away) else None)

            results.append({
                "id": mid,
                "date": match_date,
                "time": match_time,
                "sport": "TENNIS",
                "status": status,
                "home": home,
                "away": away,
                "score": g.get("score"),
                "winner": winner,
                "factors": {
                    "h2h": "brak danych",
                    "injuries": "Brak automatycznego raportu",
                    "injuryDelta": 0,
                    "formHome": "",
                    "formAway": "",
                    "statsHome": "Źródło: Live Tennis API",
                    "statsAway": "Źródło: Live Tennis API",
                    "statsEdge": 50,
                    "conditionsEdge": 50,
                    "conditionsNote": g.get("surface") or "Standardowe warunki",
                },
            })

    return results


def main():
    now_warsaw = datetime.now(WARSAW_TZ)
    dates_to_fetch = [
        (now_warsaw - timedelta(days=1)).strftime("%Y-%m-%d"),
        now_warsaw.strftime("%Y-%m-%d"),
        (now_warsaw + timedelta(days=1)).strftime("%Y-%m-%d"),
    ]

    standings = {}
    try:
        standings = get_standings_map()
    except Exception as e:
        print(f"Ostrzeżenie: nie udało się pobrać tabeli NHL: {e}")

    existing = load_matches()
    # Zachowujemy poprawne wpisy NHL (numeryczne ID) oraz wszystkie wpisy tenisa
    by_id = {
        m["id"]: m for m in existing
        if (str(m.get("id", "")).startswith("nhl-") and str(m["id"])[4:].isdigit())
        or str(m.get("id", "")).startswith("tennis-")
    }

    # 1. Aktualizacja NHL
    for d in dates_to_fetch:
        try:
            for match in fetch_nhl_matches_for_date(d, standings):
                mid = match["id"]
                if mid in by_id:
                    by_id[mid].update({
                        "date": match["date"],
                        "time": match["time"],
                        "status": match["status"],
                        "score": match["score"],
                        "winner": match["winner"],
                    })
                    if by_id[mid].get("factors", {}).get("h2h") in ("0-0", "brak danych", None):
                        by_id[mid]["factors"] = match["factors"]
                else:
                    by_id[mid] = match
        except Exception as e:
            print(f"Błąd pobierania NHL dla {d}: {e}")

    # 2. Aktualizacja Tenisa
    for match in fetch_tennis_matches():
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

    updated_list = sorted(by_id.values(), key=lambda x: (x["date"], x.get("time", "")), reverse=True)
    save_matches(updated_list)
    print(f"Zapisano {len(updated_list)} meczów (NHL + Tenis) w {DATA_PATH}")


if __name__ == "__main__":
    main()
