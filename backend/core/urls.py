from django.urls import path
from .views import health, ready

app_name = "core"
urlpatterns = [path("health/", health, name="health"), path("ready/", ready, name="ready")]
