import secrets
import string

from django.db import models


ROOM_CODE_ALPHABET = string.ascii_uppercase + "23456789"


def make_room_code():
    return "".join(secrets.choice(ROOM_CODE_ALPHABET) for _ in range(8))


class GameRoom(models.Model):
    RoomName = models.CharField(max_length=15, unique=True, default=make_room_code)
    is_active = models.BooleanField(default=True)
    phase = models.CharField(max_length=12, default="waiting")
    target_score = models.PositiveSmallIntegerField(default=10)
    round_number = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.RoomName


class Player(models.Model):
    name = models.CharField(max_length=20)
    score = models.PositiveIntegerField(default=0)
    room = models.ForeignKey(GameRoom, on_delete=models.CASCADE, related_name="players")
    is_host = models.BooleanField(default=False)
    is_ready = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("room", "name"), name="unique_player_name_per_room"),
        ]
        ordering = ("id",)

    def __str__(self):
        return self.name


class Round(models.Model):
    PROMPT = "prompt"
    ANSWERS = "answers"
    JUDGING = "judging"
    RESULT = "result"
    STATES = [
        (PROMPT, "Write a prompt"),
        (ANSWERS, "Submit answers"),
        (JUDGING, "Judge answers"),
        (RESULT, "Round result"),
    ]

    room = models.ForeignKey(GameRoom, on_delete=models.CASCADE, related_name="rounds")
    number = models.PositiveIntegerField()
    curator = models.ForeignKey(Player, on_delete=models.CASCADE, related_name="curated_rounds")
    prompt = models.CharField(max_length=250, blank=True)
    state = models.CharField(max_length=10, choices=STATES, default=PROMPT)
    deadline = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("number",)
        constraints = [
            models.UniqueConstraint(fields=("room", "number"), name="unique_round_number_per_room"),
        ]

    def __str__(self):
        return f"{self.room} — round {self.number}"


class Answer(models.Model):
    round = models.ForeignKey(Round, on_delete=models.CASCADE, related_name="answers")
    player = models.ForeignKey(Player, on_delete=models.CASCADE, related_name="answers")
    text = models.CharField(max_length=160)
    anonymous_order = models.CharField(max_length=12, default="")
    is_winner = models.BooleanField(default=False)
    submitted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("anonymous_order",)
        constraints = [
            models.UniqueConstraint(fields=("round", "player"), name="one_answer_per_player_per_round"),
        ]

    def __str__(self):
        return f"Answer for {self.round}"
