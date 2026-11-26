"""SQLite data layer for the Pictionary web app."""

import csv
import io
import os
import sqlite3
from typing import Optional

from starter_words import STARTER_WORDS

STANDARD_CATEGORY_ORDER = ["Easy", "Medium", "Hard"]
HEADER_WORDS = {"word", "words", "term", "terms", "clue", "clues", "prompt"}


def get_default_db_path() -> str:
    return os.environ.get(
        "DB_PATH",
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "pictionary.db"),
    )


def get_connection(db_path: Optional[str] = None) -> sqlite3.Connection:
    path = db_path or get_default_db_path()
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    conn = sqlite3.connect(path, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db(db_path: Optional[str] = None) -> None:
    """Create tables and seed starter teams and words on first run."""
    conn = get_connection(db_path)
    try:
        with conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS app_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS teams (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    score INTEGER NOT NULL DEFAULT 0,
                    sort_order INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS words (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    text TEXT NOT NULL,
                    text_lower TEXT NOT NULL UNIQUE,
                    category TEXT NOT NULL DEFAULT 'Medium',
                    used INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS game_state (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    current_team_id INTEGER,
                    current_word_id INTEGER,
                    selected_category TEXT NOT NULL DEFAULT 'All',
                    FOREIGN KEY (current_team_id) REFERENCES teams(id) ON DELETE SET NULL,
                    FOREIGN KEY (current_word_id) REFERENCES words(id) ON DELETE SET NULL
                );

                INSERT OR IGNORE INTO game_state (id, selected_category) VALUES (1, 'All');
                """
            )

            seeded = conn.execute(
                "SELECT value FROM app_meta WHERE key = 'seeded'"
            ).fetchone()
            if not seeded:
                conn.execute(
                    "INSERT INTO teams (name, score, sort_order) VALUES (?, 0, 1)",
                    ("Team 1",),
                )
                conn.execute(
                    "INSERT INTO teams (name, score, sort_order) VALUES (?, 0, 2)",
                    ("Team 2",),
                )
                first_team = conn.execute(
                    "SELECT id FROM teams ORDER BY sort_order, id LIMIT 1"
                ).fetchone()
                if first_team:
                    conn.execute(
                        "UPDATE game_state SET current_team_id = ? WHERE id = 1",
                        (first_team["id"],),
                    )
                import_words(conn, STARTER_WORDS, replace=False)
                conn.execute(
                    "INSERT INTO app_meta (key, value) VALUES ('seeded', '1')"
                )
    finally:
        conn.close()


# --- Teams & Scoring ---


def get_teams(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT id, name, score, sort_order FROM teams ORDER BY sort_order, id"
    ).fetchall()
    return [dict(r) for r in rows]


def add_team(conn: sqlite3.Connection, name: str) -> Optional[dict]:
    clean = name.strip()
    if not clean:
        return None
    with conn:
        max_order = conn.execute(
            "SELECT COALESCE(MAX(sort_order), 0) AS m FROM teams"
        ).fetchone()["m"]
        cur = conn.execute(
            "INSERT INTO teams (name, score, sort_order) VALUES (?, 0, ?)",
            (clean[:40], max_order + 1),
        )
        team_id = cur.lastrowid
        # If no current team is selected yet, select this new team.
        state = conn.execute(
            "SELECT current_team_id FROM game_state WHERE id = 1"
        ).fetchone()
        if state and state["current_team_id"] is None:
            conn.execute(
                "UPDATE game_state SET current_team_id = ? WHERE id = 1",
                (team_id,),
            )
    row = conn.execute(
        "SELECT id, name, score, sort_order FROM teams WHERE id = ?",
        (team_id,),
    ).fetchone()
    return dict(row) if row else None


def rename_team(conn: sqlite3.Connection, team_id: int, new_name: str) -> Optional[dict]:
    clean = new_name.strip()
    if not clean:
        return None
    with conn:
        conn.execute(
            "UPDATE teams SET name = ? WHERE id = ?",
            (clean[:40], team_id),
        )
    row = conn.execute(
        "SELECT id, name, score, sort_order FROM teams WHERE id = ?",
        (team_id,),
    ).fetchone()
    return dict(row) if row else None


def delete_team(conn: sqlite3.Connection, team_id: int) -> None:
    with conn:
        conn.execute("DELETE FROM teams WHERE id = ?", (team_id,))
        state = conn.execute(
            "SELECT current_team_id FROM game_state WHERE id = 1"
        ).fetchone()
        if state and state["current_team_id"] is None:
            first_team = conn.execute(
                "SELECT id FROM teams ORDER BY sort_order, id LIMIT 1"
            ).fetchone()
            if first_team:
                conn.execute(
                    "UPDATE game_state SET current_team_id = ? WHERE id = 1",
                    (first_team["id"],),
                )


def adjust_score(conn: sqlite3.Connection, team_id: int, delta: int) -> Optional[dict]:
    with conn:
        conn.execute(
            "UPDATE teams SET score = MAX(0, score + ?) WHERE id = ?",
            (delta, team_id),
        )
    row = conn.execute(
        "SELECT id, name, score, sort_order FROM teams WHERE id = ?",
        (team_id,),
    ).fetchone()
    return dict(row) if row else None


def reset_scores(conn: sqlite3.Connection) -> None:
    with conn:
        conn.execute("UPDATE teams SET score = 0")


# --- Game State & Turns ---


def get_game_state(conn: sqlite3.Connection) -> dict:
    teams = get_teams(conn)
    state = conn.execute(
        "SELECT current_team_id, current_word_id, selected_category FROM game_state WHERE id = 1"
    ).fetchone()

    current_team = None
    if teams:
        for t in teams:
            if state and t["id"] == state["current_team_id"]:
                current_team = t
                break
        if current_team is None:
            current_team = teams[0]
            with conn:
                conn.execute(
                    "UPDATE game_state SET current_team_id = ? WHERE id = 1",
                    (current_team["id"],),
                )

    current_word = None
    if state and state["current_word_id"] is not None:
        w = conn.execute(
            "SELECT id, text, category, used FROM words WHERE id = ?",
            (state["current_word_id"],),
        ).fetchone()
        if w:
            current_word = dict(w)

    selected_category = state["selected_category"] if state else "All"
    categories = get_categories(conn)
    valid_cat_names = {"All"} | {c["name"] for c in categories}
    if selected_category not in valid_cat_names:
        selected_category = "All"
        with conn:
            conn.execute(
                "UPDATE game_state SET selected_category = 'All' WHERE id = 1"
            )

    stats = get_word_stats(conn)
    remaining_in_category = get_unused_count(conn, selected_category)

    return {
        "teams": teams,
        "current_team": current_team,
        "current_word": current_word,
        "selected_category": selected_category,
        "categories": categories,
        "stats": stats,
        "remaining_in_category": remaining_in_category,
    }


def set_current_team(conn: sqlite3.Connection, team_id: int) -> None:
    exists = conn.execute("SELECT id FROM teams WHERE id = ?", (team_id,)).fetchone()
    if exists:
        with conn:
            conn.execute(
                "UPDATE game_state SET current_team_id = ?, current_word_id = NULL WHERE id = 1",
                (team_id,),
            )


def next_team(conn: sqlite3.Connection) -> Optional[dict]:
    teams = get_teams(conn)
    if not teams:
        return None
    state = conn.execute(
        "SELECT current_team_id FROM game_state WHERE id = 1"
    ).fetchone()
    current_id = state["current_team_id"] if state else None
    ids = [t["id"] for t in teams]
    if current_id in ids:
        next_idx = (ids.index(current_id) + 1) % len(ids)
    else:
        next_idx = 0
    chosen = teams[next_idx]
    with conn:
        conn.execute(
            "UPDATE game_state SET current_team_id = ?, current_word_id = NULL WHERE id = 1",
            (chosen["id"],),
        )
    return chosen


def set_selected_category(conn: sqlite3.Connection, category: str) -> str:
    clean = (category or "All").strip() or "All"
    if clean != "All":
        exists = conn.execute(
            "SELECT 1 FROM words WHERE category = ? LIMIT 1", (clean,)
        ).fetchone()
        if not exists:
            clean = "All"
    with conn:
        conn.execute(
            "UPDATE game_state SET selected_category = ? WHERE id = 1", (clean,)
        )
    return clean


def new_game(conn: sqlite3.Connection) -> None:
    """Reset teams to default Team 1 & Team 2, reset scores, and mark all words unused."""
    with conn:
        conn.execute(
            "UPDATE game_state SET current_team_id = NULL, current_word_id = NULL WHERE id = 1"
        )
        conn.execute("DELETE FROM teams")
        cur1 = conn.execute(
            "INSERT INTO teams (name, score, sort_order) VALUES (?, 0, 1)",
            ("Team 1",),
        )
        conn.execute(
            "INSERT INTO teams (name, score, sort_order) VALUES (?, 0, 2)",
            ("Team 2",),
        )
        conn.execute("UPDATE words SET used = 0")
        conn.execute(
            "UPDATE game_state SET current_team_id = ?, current_word_id = NULL WHERE id = 1",
            (cur1.lastrowid,),
        )


# --- Words ---


def get_unused_count(conn: sqlite3.Connection, category: str = "All") -> int:
    if category == "All":
        row = conn.execute("SELECT COUNT(*) AS c FROM words WHERE used = 0").fetchone()
    else:
        row = conn.execute(
            "SELECT COUNT(*) AS c FROM words WHERE used = 0 AND category = ?",
            (category,),
        ).fetchone()
    return row["c"]


def draw_word(conn: sqlite3.Connection, category: Optional[str] = None) -> Optional[dict]:
    """Pick a random unused word, mark it used so it is never repeated, and store as current."""
    if category is not None:
        selected = set_selected_category(conn, category)
    else:
        state = conn.execute(
            "SELECT selected_category FROM game_state WHERE id = 1"
        ).fetchone()
        selected = state["selected_category"] if state else "All"

    with conn:
        if selected == "All":
            row = conn.execute(
                "SELECT id, text, category FROM words WHERE used = 0 ORDER BY RANDOM() LIMIT 1"
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT id, text, category FROM words WHERE used = 0 AND category = ? ORDER BY RANDOM() LIMIT 1",
                (selected,),
            ).fetchone()

        if not row:
            conn.execute("UPDATE game_state SET current_word_id = NULL WHERE id = 1")
            return None

        conn.execute("UPDATE words SET used = 1 WHERE id = ?", (row["id"],))
        conn.execute(
            "UPDATE game_state SET current_word_id = ? WHERE id = 1", (row["id"],)
        )
        return {"id": row["id"], "text": row["text"], "category": row["category"]}


def reset_used_words(conn: sqlite3.Connection) -> None:
    with conn:
        conn.execute("UPDATE words SET used = 0")
        conn.execute("UPDATE game_state SET current_word_id = NULL WHERE id = 1")


def get_categories(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """
        SELECT category AS name,
               COUNT(*) AS total,
               SUM(CASE WHEN used = 0 THEN 1 ELSE 0 END) AS unused
        FROM words
        GROUP BY category
        """
    ).fetchall()

    def sort_key(item: dict):
        name = item["name"]
        if name in STANDARD_CATEGORY_ORDER:
            return (0, STANDARD_CATEGORY_ORDER.index(name), name.lower())
        return (1, 0, name.lower())

    items = [dict(r) for r in rows]
    items.sort(key=sort_key)
    return items


def get_word_stats(conn: sqlite3.Connection) -> dict:
    row = conn.execute(
        """
        SELECT COUNT(*) AS total,
               COALESCE(SUM(CASE WHEN used = 0 THEN 1 ELSE 0 END), 0) AS unused,
               COALESCE(SUM(CASE WHEN used = 1 THEN 1 ELSE 0 END), 0) AS used
        FROM words
        """
    ).fetchone()
    return {
        "total": row["total"],
        "unused": row["unused"],
        "used": row["used"],
    }


def get_all_words(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT id, text, category, used FROM words ORDER BY category, text COLLATE NOCASE"
    ).fetchall()
    return [dict(r) for r in rows]


def normalize_category(raw: str, default: str = "Medium") -> str:
    clean = (raw or "").strip()
    if not clean:
        return default
    lower = clean.lower()
    if lower in ("easy", "medium", "hard"):
        return lower.capitalize()
    return clean[:30]


def parse_word_upload(
    content: str, filename: str = "", default_category: str = "Medium"
) -> list[tuple[str, str]]:
    """Parse .txt (one word per line) or .csv (word[,category]) into (word, category) pairs."""
    default_cat = normalize_category(default_category, "Medium")
    text = (content or "").lstrip("\ufeff")
    if not text.strip():
        return []

    is_csv = filename.lower().endswith(".csv")
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not is_csv:
        # Also detect pasted CSV lines like "Elephant,Easy"
        comma_lines = sum(1 for ln in lines[:10] if "," in ln)
        if comma_lines > 0 and comma_lines >= len(lines[:10]) / 2:
            is_csv = True

    pairs: list[tuple[str, str]] = []
    if is_csv:
        reader = csv.reader(io.StringIO(text))
        for idx, row in enumerate(reader):
            if not row:
                continue
            word = row[0].strip()
            if not word:
                continue
            cat = row[1].strip() if len(row) > 1 else ""
            # Auto-skip header row like "word,category" or "word,difficulty"
            if idx == 0 and word.lower() in HEADER_WORDS:
                continue
            pairs.append((word[:80], normalize_category(cat, default_cat)))
    else:
        for idx, line in enumerate(lines):
            word = line.strip()
            if not word:
                continue
            if idx == 0 and word.lower() in HEADER_WORDS:
                continue
            pairs.append((word[:80], default_cat))

    return pairs


def import_words(
    conn: sqlite3.Connection, pairs: list[tuple[str, str]], replace: bool = False
) -> tuple[int, int]:
    """Insert words into DB, deduplicating case-insensitively. Returns (added, skipped)."""
    added = 0
    skipped = 0
    with conn:
        if replace:
            conn.execute("UPDATE game_state SET current_word_id = NULL WHERE id = 1")
            conn.execute("DELETE FROM words")
        for word, category in pairs:
            clean_word = word.strip()
            if not clean_word:
                continue
            clean_cat = normalize_category(category)
            cur = conn.execute(
                "INSERT OR IGNORE INTO words (text, text_lower, category, used) VALUES (?, ?, ?, 0)",
                (clean_word, clean_word.lower(), clean_cat),
            )
            if cur.rowcount == 1:
                added += 1
            else:
                skipped += 1
    return added, skipped


def restore_starter_words(
    conn: sqlite3.Connection, replace: bool = False
) -> tuple[int, int]:
    return import_words(conn, STARTER_WORDS, replace=replace)
