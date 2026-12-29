from unittest.mock import patch
from k8s_proactive_demo import post_json


class FakeResponse:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def read(self):
        return b"not-json"


class FakeOpener:
    def open(self, *args, **kwargs):
        return FakeResponse()


try:
    with patch("urllib.request.build_opener", return_value=FakeOpener()):
        post_json("http://127.0.0.1:8001/predict", {})
except RuntimeError as exc:
    print("TEST RESULT:", exc)
