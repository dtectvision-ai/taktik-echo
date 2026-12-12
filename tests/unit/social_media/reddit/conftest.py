"""Every Reddit replay types through a simulated Taktik Keyboard."""

import pytest
from unit.social_media.reddit.replay import route_keyboard


@pytest.fixture(autouse=True)
def taktik_keyboard(monkeypatch):
    route_keyboard(monkeypatch)
