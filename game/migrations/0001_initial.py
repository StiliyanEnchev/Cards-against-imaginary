from django.db import migrations, models
import django.db.models.deletion
import game.models


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="GameRoom",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("RoomName", models.CharField(default=game.models.make_room_code, max_length=15, unique=True)),
                ("is_active", models.BooleanField(default=True)),
                ("phase", models.CharField(default="waiting", max_length=12)),
                ("target_score", models.PositiveSmallIntegerField(default=10)),
                ("round_number", models.PositiveIntegerField(default=0)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
        ),
        migrations.CreateModel(
            name="Player",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=20)),
                ("score", models.PositiveIntegerField(default=0)),
                ("is_host", models.BooleanField(default=False)),
                ("is_ready", models.BooleanField(default=False)),
                ("room", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="players", to="game.gameroom")),
            ],
            options={"ordering": ("id",)},
        ),
        migrations.CreateModel(
            name="Round",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("number", models.PositiveIntegerField()),
                ("prompt", models.CharField(blank=True, max_length=250)),
                ("state", models.CharField(choices=[("prompt", "Write a prompt"), ("answers", "Submit answers"), ("judging", "Judge answers"), ("result", "Round result")], default="prompt", max_length=10)),
                ("deadline", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("curator", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="curated_rounds", to="game.player")),
                ("room", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="rounds", to="game.gameroom")),
            ],
            options={"ordering": ("number",)},
        ),
        migrations.CreateModel(
            name="Answer",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("text", models.CharField(max_length=160)),
                ("anonymous_order", models.CharField(default="", max_length=12)),
                ("is_winner", models.BooleanField(default=False)),
                ("submitted_at", models.DateTimeField(auto_now_add=True)),
                ("player", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="answers", to="game.player")),
                ("round", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="answers", to="game.round")),
            ],
            options={"ordering": ("anonymous_order",)},
        ),
        migrations.AddConstraint(model_name="player", constraint=models.UniqueConstraint(fields=("room", "name"), name="unique_player_name_per_room")),
        migrations.AddConstraint(model_name="round", constraint=models.UniqueConstraint(fields=("room", "number"), name="unique_round_number_per_room")),
        migrations.AddConstraint(model_name="answer", constraint=models.UniqueConstraint(fields=("round", "player"), name="one_answer_per_player_per_round")),
    ]
