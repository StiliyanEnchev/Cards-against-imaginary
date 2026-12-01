from django.urls import path
from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("game_room/", views.game_room, name="game_room"),
    path("<str:room_name>/", views.game_room, name="room"),
]
