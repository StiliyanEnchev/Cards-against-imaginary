from datetime import timedelta
import secrets
import string

from django.contrib import messages
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .models import Answer, GameRoom, Player, Round


ROUND_SECONDS = 60
MINIMUM_PLAYERS = 3


def home(request):
    return render(request, "game.html")


def _player_for_request(request, room):
    player_id = request.session.get(f"player_{room.pk}")
    if not player_id:
        return None
    return room.players.filter(pk=player_id).first()


def _start_round(room):
    players = list(room.players.order_by("id"))
    if len(players) < MINIMUM_PLAYERS:
        return None
    curator = players[room.round_number % len(players)]
    room.round_number += 1
    room.phase = "playing"
    room.save(update_fields=("round_number", "phase"))
    return Round.objects.create(
        room=room,
        number=room.round_number,
        curator=curator,
        state=Round.PROMPT,
        deadline=timezone.now() + timedelta(seconds=ROUND_SECONDS),
    )


def _advance_if_expired(room, round_):
    if not round_ or not round_.deadline or timezone.now() < round_.deadline:
        return
    if round_.state == Round.PROMPT:
        round_.state = Round.RESULT
        round_.deadline = None
        round_.save(update_fields=("state", "deadline"))
        room.phase = "result"
        room.save(update_fields=("phase",))
    elif round_.state == Round.ANSWERS:
        round_.state = Round.JUDGING
        round_.deadline = timezone.now() + timedelta(seconds=ROUND_SECONDS)
        round_.save(update_fields=("state", "deadline"))
    elif round_.state == Round.JUDGING:
        answer = round_.answers.order_by("anonymous_order").first()
        if answer:
            _award_answer(room, round_, answer)
        else:
            round_.state = Round.RESULT
            round_.deadline = None
            round_.save(update_fields=("state", "deadline"))
            room.phase = "result"
            room.save(update_fields=("phase",))


def _award_answer(room, round_, answer):
    if round_.state != Round.JUDGING:
        return
    answer.is_winner = True
    answer.save(update_fields=("is_winner",))
    answer.player.score += 1
    answer.player.save(update_fields=("score",))
    round_.state = Round.RESULT
    round_.deadline = None
    round_.save(update_fields=("state", "deadline"))
    room.phase = "finished" if answer.player.score >= room.target_score else "result"
    room.save(update_fields=("phase",))


def _redirect_room(room):
    return redirect("room", room_name=room.RoomName)


def game_room(request, room_name=None):
    if request.method == "POST" and not room_name:
        title = request.POST.get("game_name", "").strip()
        player_name = request.POST.get("username", "").strip()
        try:
            target_score = int(request.POST.get("target_score", "10"))
        except (TypeError, ValueError):
            target_score = 10
        if not player_name or len(player_name) > 20 or not 1 <= target_score <= 50:
            messages.error(request, "Enter a name (up to 20 characters) and choose a target from 1 to 50.")
            return redirect("home")
        alphabet = string.ascii_uppercase + "23456789"
        room = None
        for _ in range(5):
            code = "".join(secrets.choice(alphabet) for _ in range(8))
            try:
                with transaction.atomic():
                    room = GameRoom.objects.create(RoomName=code, target_score=target_score)
                break
            except IntegrityError:
                continue
        if room is None:
            messages.error(request, "Could not create a room. Please try again.")
            return redirect("home")
        if title:
            room.display_name = title
        player = Player.objects.create(name=player_name, room=room, is_host=True, is_ready=True)
        request.session[f"player_{room.pk}"] = player.pk
        return _redirect_room(room)

    if not room_name:
        return redirect("home")
    room = get_object_or_404(GameRoom, RoomName=room_name.upper())
    player = _player_for_request(request, room)

    if request.method == "POST":
        action = request.POST.get("action", "")
        if action == "join":
            player_name = request.POST.get("username", "").strip()
            if room.phase != "waiting":
                messages.error(request, "This game has already started.")
            elif not player_name or len(player_name) > 20:
                messages.error(request, "Choose a name up to 20 characters long.")
            elif room.players.filter(name__iexact=player_name).exists():
                messages.error(request, "That name is already in this room. Please choose another.")
            else:
                player = Player.objects.create(name=player_name, room=room)
                request.session[f"player_{room.pk}"] = player.pk
            return _redirect_room(room)

        if not player:
            messages.error(request, "Join the room before taking part in the game.")
            return _redirect_room(room)
        round_ = room.rounds.order_by("-number").first()
        _advance_if_expired(room, round_)
        round_ = room.rounds.order_by("-number").first()

        if action == "ready" and room.phase == "waiting":
            player.is_ready = not player.is_ready
            player.save(update_fields=("is_ready",))
        elif action == "start" and player.is_host and room.phase == "waiting":
            ready_count = room.players.filter(is_ready=True).count()
            if ready_count < MINIMUM_PLAYERS:
                messages.error(request, f"At least {MINIMUM_PLAYERS} players must be ready to start.")
            else:
                _start_round(room)
        elif action == "prompt" and round_ and round_.state == Round.PROMPT and player == round_.curator:
            prompt = request.POST.get("prompt", "").strip()
            if len(prompt) > 250 or "_____" not in prompt:
                messages.error(request, "Include the blank as five underscores (_____) in your sentence.")
            else:
                round_.prompt = prompt
                round_.state = Round.ANSWERS
                round_.deadline = timezone.now() + timedelta(seconds=ROUND_SECONDS)
                round_.save(update_fields=("prompt", "state", "deadline"))
                if round_.answers.count() >= room.players.exclude(pk=round_.curator_id).count():
                    round_.state = Round.JUDGING
                    round_.deadline = timezone.now() + timedelta(seconds=ROUND_SECONDS)
                    round_.save(update_fields=("state", "deadline"))
        elif action == "answer" and round_ and round_.state == Round.ANSWERS and player != round_.curator:
            text = request.POST.get("answer", "").strip()
            if not text or len(text) > 160:
                messages.error(request, "Your answer must be between 1 and 160 characters.")
            elif not round_.answers.filter(player=player).exists():
                Answer.objects.create(
                    round=round_, player=player, text=text,
                    anonymous_order=secrets.token_hex(6),
                )
                if round_.answers.count() >= room.players.exclude(pk=round_.curator_id).count():
                    round_.state = Round.JUDGING
                    round_.deadline = timezone.now() + timedelta(seconds=ROUND_SECONDS)
                    round_.save(update_fields=("state", "deadline"))
        elif action == "choose" and round_ and round_.state == Round.JUDGING and player == round_.curator:
            answer = round_.answers.filter(pk=request.POST.get("answer_id")).first()
            if answer:
                _award_answer(room, round_, answer)
        elif action == "next" and player.is_host and room.phase == "result":
            if not _start_round(room):
                messages.error(request, f"At least {MINIMUM_PLAYERS} players are needed for another round.")
        elif action == "restart" and player.is_host and room.phase == "finished":
            room.rounds.all().delete()
            room.players.update(score=0, is_ready=False)
            player.is_ready = True
            player.save(update_fields=("is_ready",))
            room.round_number = 0
            room.phase = "waiting"
            room.save(update_fields=("round_number", "phase"))
        return _redirect_room(room)

    if not player:
        return render(request, "enter_username.html", {"room": room, "room_name": room.RoomName})

    round_ = room.rounds.order_by("-number").first()
    _advance_if_expired(room, round_)
    round_ = room.rounds.order_by("-number").first()
    answers = round_.answers.all() if round_ else []
    has_answer = bool(round_ and round_.answers.filter(player=player).exists())
    eligible_count = room.players.exclude(pk=round_.curator_id).count() if round_ else 0
    submitted_count = round_.answers.count() if round_ else 0
    context = {
        "room": room,
        "room_name": room.RoomName,
        "player": player,
        "players": room.players.all(),
        "round": round_,
        "answers": answers,
        "has_answer": has_answer,
        "eligible_count": eligible_count,
        "submitted_count": submitted_count,
        "deadline_timestamp": int(round_.deadline.timestamp() * 1000) if round_ and round_.deadline else None,
        "invite_url": request.build_absolute_uri(),
    }
    return render(request, "room.html", context)


def game(request):
    return home(request)
