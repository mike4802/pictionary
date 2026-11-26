"""Automated tests for the Pictionary Flask application."""

import io
import os
import tempfile
import unittest

import db
from app import create_app


class PictionaryAppTestCase(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmpdir.name, "test.db")
        self.app = create_app(
            {
                "TESTING": True,
                "DB_PATH": self.db_path,
                "APP_PIN": "4321",
                "SECRET_KEY": "test-secret",
            }
        )
        self.client = self.app.test_client()

    def tearDown(self):
        self.tmpdir.cleanup()

    def login(self, pin="4321"):
        return self.client.post("/login", data={"pin": pin}, follow_redirects=True)

    def test_pin_protection_and_login(self):
        # Unauthenticated requests redirect to /login
        res = self.client.get("/")
        self.assertEqual(res.status_code, 302)
        self.assertIn("/login", res.headers["Location"])

        # API returns 401 when unauthenticated
        api_res = self.client.post("/api/word/draw")
        self.assertEqual(api_res.status_code, 401)

        # Health endpoint is always accessible
        health = self.client.get("/health")
        self.assertEqual(health.status_code, 200)

        # Wrong PIN fails
        bad = self.login("0000")
        self.assertIn(b"Incorrect PIN", bad.data)

        # Correct PIN unlocks the app
        ok = self.login("4321")
        self.assertEqual(ok.status_code, 200)
        self.assertIn(b"Scoreboard", ok.data)

    def test_teams_and_scoring(self):
        self.login()

        # Add a third team
        res = self.client.post(
            "/teams/add", data={"name": "Kids"}, follow_redirects=True
        )
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Kids", res.data)

        conn = db.get_connection(self.db_path)
        teams = db.get_teams(conn)
        conn.close()
        self.assertEqual(len(teams), 3)
        kids_id = next(t["id"] for t in teams if t["name"] == "Kids")

        # Increment score twice
        self.client.post("/api/score", json={"team_id": kids_id, "delta": 1})
        r = self.client.post("/api/score", json={"team_id": kids_id, "delta": 1})
        self.assertEqual(r.get_json()["team"]["score"], 2)

        # Decrement score once
        r = self.client.post("/api/score", json={"team_id": kids_id, "delta": -1})
        self.assertEqual(r.get_json()["team"]["score"], 1)

        # Floor at 0
        self.client.post("/api/score", json={"team_id": kids_id, "delta": -1})
        r = self.client.post("/api/score", json={"team_id": kids_id, "delta": -1})
        self.assertEqual(r.get_json()["team"]["score"], 0)

        # Score again then reset all
        self.client.post("/api/score", json={"team_id": kids_id, "delta": 1})
        reset = self.client.post("/api/scores/reset")
        self.assertTrue(all(t["score"] == 0 for t in reset.get_json()["teams"]))

        # Rename team
        ren = self.client.post(
            f"/teams/{kids_id}/rename",
            data={"name": "Super Kids"},
            follow_redirects=True,
        )
        self.assertEqual(ren.status_code, 200)
        self.assertIn(b"Super Kids", ren.data)

        # Empty rename is rejected
        bad_ren = self.client.post(
            f"/teams/{kids_id}/rename",
            data={"name": "   "},
            follow_redirects=True,
        )
        self.assertIn(b"Team name cannot be empty", bad_ren.data)

        # Delete team
        self.client.post(f"/teams/{kids_id}/delete", follow_redirects=True)
        conn = db.get_connection(self.db_path)
        remaining = db.get_teams(conn)
        conn.close()
        self.assertEqual(len(remaining), 2)

    def test_word_upload_and_no_repeats(self):
        self.login()

        # Replace starter list with 3 known words via CSV upload
        csv_data = "word,category\nZebra,Easy\nVolcano,Medium\nEclipse,Hard\n"
        res = self.client.post(
            "/words/upload",
            data={
                "file": (io.BytesIO(csv_data.encode("utf-8")), "words.csv"),
                "mode": "replace",
                "default_category": "Medium",
            },
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Replaced word list with 3 words", res.data)

        # Draw all 3 words (using draw + skip) and verify no duplicates
        seen = set()
        for endpoint in ("/api/word/draw", "/api/word/skip", "/api/word/draw"):
            r = self.client.post(endpoint).get_json()
            self.assertFalse(r["empty"])
            word_text = r["word"]["text"]
            self.assertNotIn(word_text, seen)
            seen.add(word_text)
        self.assertEqual(seen, {"Zebra", "Volcano", "Eclipse"})

        # Fourth draw reports empty pool
        r4 = self.client.post("/api/word/draw").get_json()
        self.assertTrue(r4["empty"])
        self.assertIsNone(r4["word"])

        # Reset used words makes all 3 available again
        self.client.post("/words/reset-used", follow_redirects=True)
        r5 = self.client.post("/api/word/draw", json={"category": "Easy"}).get_json()
        self.assertFalse(r5["empty"])
        self.assertEqual(r5["word"]["text"], "Zebra")

        # Next Easy draw is empty even though Medium/Hard still exist
        r6 = self.client.post("/api/word/draw", json={"category": "Easy"}).get_json()
        self.assertTrue(r6["empty"])

    def test_paste_txt_upload_append_and_dedupe(self):
        self.login()
        res = self.client.post(
            "/words/upload",
            data={
                "pasted_words": "Apple\nCustom Word 1\nCustom Word 2\n",
                "mode": "append",
                "default_category": "Hard",
            },
            follow_redirects=True,
        )
        self.assertEqual(res.status_code, 200)
        # "Apple" is already in starter list so 2 added, 1 duplicate skipped
        self.assertIn(b"Added 2 words", res.data)
        self.assertIn(b"1 duplicate skipped", res.data)

    def test_turn_cycling_and_new_game(self):
        self.login()
        r1 = self.client.post("/api/turn/next").get_json()
        self.assertEqual(r1["current_team"]["name"], "Team 2")
        r2 = self.client.post("/api/turn/next").get_json()
        self.assertEqual(r2["current_team"]["name"], "Team 1")

        # Rename Team 1, add a 3rd team, draw a word, add a point, then start New Game
        team1_id = r2["current_team"]["id"]
        self.client.post(f"/teams/{team1_id}/rename", data={"name": "Artists"})
        self.client.post("/teams/add", data={"name": "Guessers"})
        self.client.post("/api/word/draw")
        self.client.post("/api/score", json={"team_id": team1_id, "delta": 1})

        ng = self.client.post("/api/game/new").get_json()
        self.assertIsNone(ng["current_word"])
        self.assertEqual(ng["stats"]["used"], 0)
        self.assertEqual([t["name"] for t in ng["teams"]], ["Team 1", "Team 2"])
        self.assertEqual(ng["current_team"]["name"], "Team 1")
        self.assertTrue(all(t["score"] == 0 for t in ng["teams"]))


if __name__ == "__main__":
    unittest.main()
