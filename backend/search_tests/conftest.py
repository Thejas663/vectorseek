"""Share one offline encoder across the integration suite."""

import socket
from unittest.mock import patch

import pytest

from app.retrieval.encoder import MiniLM


@pytest.fixture(scope="session")
def model():
    # Even the initial load must work without Python socket connections.
    with patch.object(socket.socket, "connect", side_effect=AssertionError("Unexpected network")):
        yield MiniLM()
