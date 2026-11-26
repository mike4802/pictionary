# Pictionary Web App

A clean, mobile-first Pictionary web app built with **Python (Flask)** and **SQLite**, packaged for **Docker** (container port `80` mapped to host port `5000` on EC2).  Created and steered with Gemini Neon.

## Features
- **Mobile-first UI** designed for phones and iPads with large touch targets for all ages.
- **Tap-to-Reveal Word Card** so you can pass the phone without accidentally flashing the word.
- **Never Repeats a Word** in the same game; includes a **Skip Word** button and difficulty/category filters (`Easy`, `Medium`, `Hard`, or custom).
- **Teams & Scoreboard** with clear `+`, `-`, `Reset`, and `New Game` buttons.
- **Upload or Paste Words**: supports `.txt` (one word per line), `.csv` (`word,category`), or pasting directly, plus a built-in 120-word family-friendly starter list.
- **Simple PIN Access**: protects the app when hosted on the internet (`APP_PIN`).
- **Persistent Storage**: SQLite database stored in `./data` so words and scores survive container restarts.


## TLDR Quickstart
```bash
git clone  https://github.com/mike4802/pictionary.git
cd pictionary
cp .env.example .env && nano .env   # set your APP_PIN
docker compose up -d --build
```

## Quick Start with Docker Compose (Recommended for EC2)

1. Copy the example environment file and set your PIN:
   ```bash
   cp .env.example .env
   # Edit .env and change APP_PIN to your chosen PIN
   ```

2. Build and start the container:
   ```bash
   docker compose up -d --build
   ```

3. Open on your phone or iPad:
   ```text
   http://<your-ec2-public-ip>:5000
   ```

### Running with `docker build` / `docker run` (without Compose)
```bash
docker build -t pictionary-app .
docker run -d \
  --name pictionary-app \
  -p 5000:80 \
  -e APP_PIN=1234 \
  -v "$(pwd)/data:/app/data" \
  --restart unless-stopped \
  pictionary-app
```

## Word List Upload Formats

- **Plain text (`.txt`)**: one word per line (assigned the selected Default Difficulty):
  ```text
  Lighthouse
  Skateboard
  Waterfall
  ```
- **CSV (`.csv`)**: `word,category` (header row optional):
  ```csv
  word,category
  Elephant,Easy
  Roller Coaster,Medium
  Time Travel,Hard
  ```

## Local Development (without Docker)
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
APP_PIN=1234 python app.py
```
Then visit `http://localhost:5000`.
