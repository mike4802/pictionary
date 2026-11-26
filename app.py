"""Mobile-first Pictionary web application built with Flask."""

import hmac
import os
import secrets
from datetime import timedelta

from flask import (
    Flask,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

import db


def _load_or_create_secret_key(db_path: str) -> str:
    env_key = os.environ.get("SECRET_KEY", "").strip()
    if env_key:
        return env_key
    data_dir = os.path.dirname(os.path.abspath(db_path))
    key_file = os.path.join(data_dir, ".secret_key")
    try:
        os.makedirs(data_dir, exist_ok=True)
        if os.path.exists(key_file):
            with open(key_file, "r", encoding="utf-8") as f:
                saved = f.read().strip()
                if saved:
                    return saved
        generated = secrets.token_hex(32)
        with open(key_file, "w", encoding="utf-8") as f:
            f.write(generated)
        return generated
    except OSError:
        return secrets.token_hex(32)


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__)

    db_path = db.get_default_db_path()
    app.config["DB_PATH"] = db_path
    app.config["APP_PIN"] = os.environ.get("APP_PIN", "1234").strip()
    app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024  # 2 MB max upload
    app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=30)

    if test_config:
        app.config.update(test_config)

    app.secret_key = app.config.get("SECRET_KEY") or _load_or_create_secret_key(
        app.config["DB_PATH"]
    )

    db.init_db(app.config["DB_PATH"])

    def get_db():
        if "db" not in g:
            g.db = db.get_connection(app.config["DB_PATH"])
        return g.db

    @app.teardown_appcontext
    def close_db(_exc=None):
        conn = g.pop("db", None)
        if conn is not None:
            conn.close()

    @app.before_request
    def require_pin():
        if request.endpoint in ("login", "static", "health"):
            return None
        pin = app.config.get("APP_PIN", "")
        if not pin:
            return None
        if not session.get("authenticated"):
            if request.path.startswith("/api/"):
                return jsonify({"error": "Authentication required"}), 401
            return redirect(url_for("login"))
        return None

    @app.context_processor
    def inject_globals():
        return {
            "pin_enabled": bool(app.config.get("APP_PIN", "")),
        }

    # --- Health & Auth ---

    @app.route("/health")
    def health():
        return jsonify({"status": "ok"})

    @app.route("/login", methods=["GET", "POST"])
    def login():
        pin = app.config.get("APP_PIN", "")
        if not pin or session.get("authenticated"):
            return redirect(url_for("play"))

        error = None
        if request.method == "POST":
            entered = (request.form.get("pin") or "").strip()
            if hmac.compare_digest(entered, pin):
                session.permanent = True
                session["authenticated"] = True
                return redirect(url_for("play"))
            error = "Incorrect PIN. Please try again."

        return render_template("login.html", error=error)

    @app.route("/logout", methods=["POST"])
    def logout():
        session.clear()
        return redirect(url_for("login"))

    # --- Main Pages ---

    @app.route("/")
    def play():
        state = db.get_game_state(get_db())
        return render_template("play.html", state=state, active_tab="play")

    @app.route("/teams")
    def teams_page():
        state = db.get_game_state(get_db())
        return render_template("teams.html", state=state, active_tab="teams")

    @app.route("/words")
    def words_page():
        conn = get_db()
        state = db.get_game_state(conn)
        all_words = db.get_all_words(conn)
        return render_template(
            "words.html", state=state, all_words=all_words, active_tab="words"
        )

    # --- Form Actions (Teams & Words) ---

    @app.route("/teams/add", methods=["POST"])
    def teams_add():
        name = (request.form.get("name") or "").strip()
        if not name:
            flash("Please enter a team name.", "error")
        else:
            db.add_team(get_db(), name)
            flash(f'Added team "{name}".', "success")
        return redirect(url_for("teams_page"))

    @app.route("/teams/<int:team_id>/rename", methods=["POST"])
    def teams_rename(team_id: int):
        name = (request.form.get("name") or "").strip()
        if not name:
            flash("Team name cannot be empty.", "error")
        else:
            updated = db.rename_team(get_db(), team_id, name)
            if updated:
                flash(f'Renamed team to "{updated["name"]}".', "success")
            else:
                flash("Team not found.", "error")
        return redirect(url_for("teams_page"))

    @app.route("/teams/<int:team_id>/delete", methods=["POST"])
    def teams_delete(team_id: int):
        db.delete_team(get_db(), team_id)
        flash("Team removed.", "info")
        return redirect(url_for("teams_page"))

    @app.route("/words/upload", methods=["POST"])
    def words_upload():
        mode = request.form.get("mode", "append")
        replace = mode == "replace"
        default_category = request.form.get("default_category", "Medium")

        content = ""
        filename = ""

        uploaded = request.files.get("file")
        pasted = (request.form.get("pasted_words") or "").strip()

        if uploaded and uploaded.filename:
            filename = uploaded.filename
            try:
                content = uploaded.read().decode("utf-8-sig")
            except UnicodeDecodeError:
                flash("Could not read file. Please upload a UTF-8 .txt or .csv file.", "error")
                return redirect(url_for("words_page"))
        elif pasted:
            content = pasted
        else:
            flash("Please choose a file or paste some words to upload.", "error")
            return redirect(url_for("words_page"))

        pairs = db.parse_word_upload(content, filename=filename, default_category=default_category)
        if not pairs:
            flash("No valid words found in your upload.", "error")
            return redirect(url_for("words_page"))

        added, skipped = db.import_words(get_db(), pairs, replace=replace)
        action = "Replaced word list with" if replace else "Added"
        msg = f"{action} {added} word{'s' if added != 1 else ''}."
        if skipped:
            msg += f" ({skipped} duplicate{'s' if skipped != 1 else ''} skipped.)"
        flash(msg, "success")
        return redirect(url_for("words_page"))

    @app.route("/words/reset-used", methods=["POST"])
    def words_reset_used():
        db.reset_used_words(get_db())
        flash("All words are ready to use again!", "success")
        next_url = request.form.get("next") or url_for("words_page")
        return redirect(next_url)

    @app.route("/words/restore-starter", methods=["POST"])
    def words_restore_starter():
        replace = request.form.get("mode") == "replace"
        added, _ = db.restore_starter_words(get_db(), replace=replace)
        flash(f"Loaded starter word list ({added} words added).", "success")
        return redirect(url_for("words_page"))

    # --- JSON API Endpoints (for instant mobile UI interactions) ---

    @app.route("/api/score", methods=["POST"])
    def api_score():
        data = request.get_json(silent=True) or {}
        try:
            team_id = int(data["team_id"])
            delta = int(data["delta"])
        except (KeyError, TypeError, ValueError):
            return jsonify({"error": "Invalid team_id or delta"}), 400
        if delta not in (-1, 1):
            return jsonify({"error": "delta must be 1 or -1"}), 400

        conn = get_db()
        team = db.adjust_score(conn, team_id, delta)
        if not team:
            return jsonify({"error": "Team not found"}), 404
        return jsonify({"team": team, "teams": db.get_teams(conn)})

    @app.route("/api/scores/reset", methods=["POST"])
    def api_scores_reset():
        conn = get_db()
        db.reset_scores(conn)
        return jsonify({"teams": db.get_teams(conn)})

    @app.route("/api/game/new", methods=["POST"])
    def api_new_game():
        conn = get_db()
        db.new_game(conn)
        return jsonify(db.get_game_state(conn))

    @app.route("/api/turn/next", methods=["POST"])
    def api_turn_next():
        conn = get_db()
        db.next_team(conn)
        return jsonify(db.get_game_state(conn))

    @app.route("/api/turn/select", methods=["POST"])
    def api_turn_select():
        data = request.get_json(silent=True) or {}
        try:
            team_id = int(data["team_id"])
        except (KeyError, TypeError, ValueError):
            return jsonify({"error": "Invalid team_id"}), 400
        conn = get_db()
        db.set_current_team(conn, team_id)
        return jsonify(db.get_game_state(conn))

    @app.route("/api/category", methods=["POST"])
    def api_category():
        data = request.get_json(silent=True) or {}
        category = str(data.get("category", "All"))
        conn = get_db()
        db.set_selected_category(conn, category)
        return jsonify(db.get_game_state(conn))

    @app.route("/api/word/draw", methods=["POST"])
    @app.route("/api/word/skip", methods=["POST"])
    def api_word_draw():
        data = request.get_json(silent=True) or {}
        category = data.get("category")
        conn = get_db()
        word = db.draw_word(conn, category=category)
        state = db.get_game_state(conn)
        return jsonify({"word": word, "empty": word is None, "state": state})

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=True)
