from unittest.mock import patch
from k8s_proactive_demo import post_json


def fake_open(*args, **kwargs):
    raise TimeoutError("Simulated timeout")


try:
    with patch("urllib.request.build_opener") as mock_builder:
        mock_builder.return_value.open = fake_open
        post_json("http://127.0.0.1:8001/predict", {})
except RuntimeError as exc:
    print("TEST RESULT:", exc)
