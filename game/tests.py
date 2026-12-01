from django.test import TestCase
from django.urls import reverse

from .models import Answer, GameRoom, Player, Round


class RoomFlowTests(TestCase):
    def create_room(self):
        response = self.client.post(reverse("game_room"), {
            "game_name": "Test night", "username": "Host", "target_score": "2",
        })
        self.assertEqual(response.status_code, 302)
        room = GameRoom.objects.get()
        host = room.players.get(is_host=True)
        return room, host

    def join(self, room, name):
        response = self.client.post(reverse("room", kwargs={"room_name": room.RoomName}), {
            "action": "join", "username": name,
        })
        self.assertEqual(response.status_code, 302)
        return room.players.get(name=name)

    def set_player_session(self, room, player):
        session = self.client.session
        session[f"player_{room.pk}"] = player.pk
        session.save()

    def test_create_room_generates_invite_and_host(self):
        room, host = self.create_room()
        self.assertEqual(room.phase, "waiting")
        self.assertEqual(room.target_score, 2)
        self.assertTrue(host.is_host)
        self.assertTrue(host.is_ready)
        self.assertEqual(len(room.RoomName), 8)
        response = self.client.get(reverse("room", kwargs={"room_name": room.RoomName}))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Waiting room")

    def test_requires_three_ready_players_to_start(self):
        room, host = self.create_room()
        guest = self.join(room, "Guest")
        response = self.client.post(reverse("room", kwargs={"room_name": room.RoomName}), {"action": "start"})
        self.assertEqual(response.status_code, 302)
        room.refresh_from_db()
        self.assertEqual(room.phase, "waiting")
        self.join(room, "Third")
        room.players.filter(pk=guest.pk).update(is_ready=True)
        room.players.filter(name="Third").update(is_ready=True)
        self.set_player_session(room, host)
        self.client.post(reverse("room", kwargs={"room_name": room.RoomName}), {"action": "start"})
        room.refresh_from_db()
        self.assertEqual(room.phase, "playing")
        self.assertEqual(room.rounds.count(), 1)

    def test_round_prompt_answers_and_blind_judging_award_point(self):
        room, host = self.create_room()
        guest = self.join(room, "Guest")
        third = self.join(room, "Third")
        room.players.update(is_ready=True)
        self.set_player_session(room, host)
        self.client.post(reverse("room", kwargs={"room_name": room.RoomName}), {"action": "start"})
        round_ = room.rounds.get()
        self.set_player_session(room, round_.curator)
        self.client.post(reverse("room", kwargs={"room_name": room.RoomName}), {
            "action": "prompt", "prompt": "The secret ingredient was _____.",
        })
        round_.refresh_from_db()
        self.assertEqual(round_.state, Round.ANSWERS)

        # Both non-curators must submit before the round moves to judging.
        answerers = [player for player in (guest, third) if player.pk != round_.curator_id]
        for player, text in zip(answerers, ("A tiny orchestra", "A suspiciously confident potato")):
            self.set_player_session(room, player)
            self.client.post(reverse("room", kwargs={"room_name": room.RoomName}), {
                "action": "answer", "answer": text,
            })
        round_.refresh_from_db()
        self.assertEqual(round_.answers.count(), 2)
        self.assertEqual(round_.state, Round.JUDGING)
        answer = round_.answers.first()
        winner = answer.player
        self.set_player_session(room, round_.curator)
        self.client.post(reverse("room", kwargs={"room_name": room.RoomName}), {
            "action": "choose", "answer_id": answer.pk,
        })
        answer.refresh_from_db()
        winner.refresh_from_db()
        room.refresh_from_db()
        self.assertTrue(answer.is_winner)
        self.assertEqual(winner.score, 1)
        self.assertEqual(room.phase, "result")

    def test_host_can_restart_after_target_score(self):
        room, host = self.create_room()
        self.join(room, "Guest")
        self.join(room, "Third")
        room.players.update(is_ready=True)
        self.set_player_session(room, host)
        self.client.post(reverse("room", kwargs={"room_name": room.RoomName}), {"action": "start"})
        round_ = room.rounds.get()
        answerer = room.players.exclude(pk=round_.curator_id).first()
        answer = Answer.objects.create(round=round_, player=answerer, text="A plot twist", anonymous_order="abc")
        round_.state = Round.JUDGING
        round_.save(update_fields=("state",))
        answerer.score = room.target_score - 1
        answerer.save(update_fields=("score",))
        self.set_player_session(room, round_.curator)
        self.client.post(reverse("room", kwargs={"room_name": room.RoomName}), {
            "action": "choose", "answer_id": answer.pk,
        })
        room.refresh_from_db()
        self.assertEqual(room.phase, "finished")
        response = self.client.get(reverse("room", kwargs={"room_name": room.RoomName}))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f"{answerer.name} wins!")
        self.set_player_session(room, host)
        self.client.post(reverse("room", kwargs={"room_name": room.RoomName}), {"action": "restart"})
        room.refresh_from_db()
        self.assertEqual(room.phase, "waiting")
        self.assertEqual(room.rounds.count(), 0)
        self.assertEqual(room.players.filter(score=0).count(), 3)
