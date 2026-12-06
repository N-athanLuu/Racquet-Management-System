# Helpers for reading request JSON
from flask import request


def json_body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def to_int(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None
