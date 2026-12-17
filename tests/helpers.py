import importlib.util
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_service(name: str, module: str = "app"):
    path = os.path.join(ROOT, "services", name, f"{module}.py")
    key = f"svc_{name}_{module}"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(key, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


def body(resp):
    return json.loads(resp["body"])
