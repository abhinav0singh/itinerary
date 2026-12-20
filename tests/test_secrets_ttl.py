import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services" / "common"))
from fogcommon import secrets  # noqa: E402


class _SSM:
    def __init__(self):
        self.value, self.calls = "old", 0

    def get_parameter(self, Name, WithDecryption):
        self.calls += 1
        return {"Parameter": {"Value": self.value}}


def test_rotated_key_is_picked_up_after_ttl(monkeypatch):
    ssm = _SSM()
    monkeypatch.setattr(secrets.aws, "client", lambda name: ssm)
    clock = [1000.0]
    monkeypatch.setattr(secrets.time, "monotonic", lambda: clock[0])
    secrets.clear()
    assert secrets.get("/k") == "old"
    ssm.value = "new"
    clock[0] += 10
    assert secrets.get("/k") == "old" and ssm.calls == 1  # cached
    clock[0] += secrets.TTL_S
    assert secrets.get("/k") == "new" and ssm.calls == 2
    secrets.clear()
