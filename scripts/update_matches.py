import json
import os
from datetime import datetime, timezone

DATA_PATH = os.path.join("data", "matches.json")


def load_matches():
    if not os.path.exists(DATA_PATH):
        return []
    with open(DATA_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def save_matches(matches):
    os.makedirs(os.path.dirname(DATA_PATH), exist_ok=True)
    with open(DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(matches, f, ensure_ascii=False, indent=2)


def fetch_new_or_updated_matches():
    """
    Tutaj docelowo podpinasz zapytania do API (np. NHL API / tenisowe API)
    lub scraper. Zwraca listę słowników w formacie zgodnym z matches.json.
    """
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return [
        # Przykładowy nowy wpis dodawany podczas aktualizacji
        # {
        #     "id": f"atp-{today}-sin-alc",
        #     "date": today,
        #     "sport": "TENNIS",
        #     "status": "UPCOMING",
        #     "home": "Jannik Sinner",
        #     "away": "Carlos Alcaraz",
        #     "score": None,
        #     "winner": None,
        #     "modelPrediction": "home",
        #     "modelConfidence": 53,
        #     "factors": {
        #         "h2h": "4-6",
        #         "injuries": "Brak zgłoszonych urazów",
        #         "formHome": "Z,Z,Z,P,Z",
        #         "formAway": "Z,P,Z,Z,Z"
        #     }
        # }
    ]


def main():
    existing = load_matches()
    by_id = {m["id"]: m for m in existing}

    incoming = fetch_new_or_updated_matches()
    for match in incoming:
        mid = match["id"]
        if mid in by_id:
            # Aktualizacja wyniku i statusu dla istniejącego meczu
            by_id[mid].update({
                "status": match["status"],
                "score": match.get("score"),
                "winner": match.get("winner"),
            })
        else:
            # Dopisanie nowego spotkania do historii
            by_id[mid] = match

    updated_list = list(by_id.values())
    updated_list.sort(key=lambda x: x["date"], reverse=True)
    save_matches(updated_list)
    print(f"Zapisano {len(updated_list)} spotkań w {DATA_PATH}")


if __name__ == "__main__":
    main()
