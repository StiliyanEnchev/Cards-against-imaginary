# 🃏 Cards Against Imaginary

A small multiplayer word game built with Django. Create a private room, invite friends, write a fill-in-the-blank prompt, submit anonymous answers, and let the prompt writer choose the winner.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Open <http://127.0.0.1:8000/>. Create a room and share its private invite link. Players choose display names (accounts are not required in this initial version).

## How a game works

- The host creates a room and chooses a target score (1–50; default 10).
- At least three players join and mark themselves ready before the host starts.
- The prompt writer rotates each round and has 60 seconds to submit a sentence containing `_____`.
- Everyone else has 60 seconds to submit one answer. The prompt writer sees shuffled answers without player names and chooses a winner.
- The winner gets one point. The host starts the next round; first to the target score wins. The host can restart the room.

Rooms refresh automatically for players who aren't actively typing. The countdown is displayed in the browser; the server validates phase transitions when a player loads or submits a room action.

## Tests

```bash
python manage.py test game
```
