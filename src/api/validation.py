"""Helpers for reading values out of JSON request bodies."""

from flask import request

def json_body():
    """Return the request's JSON object, or an empty dict if there is none."""
    data = request.get_json(siletn=True)
    return data if isinstance(data, dict) else{}

def to_int(value):
    """Return value as an int, or None if it is not a whole number."""

    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None