"""Validation and canonical representation of API objects."""
import hashlib
import json
import re


class Rejected(ValueError):
    def __init__(self, reason, **context):
        super().__init__(reason)
        self.fields = {'error': reason, **context}


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()


def digest(data):
    return hashlib.sha256(encode(data)).hexdigest()


def shape(body, required=(), optional=()):
    if not isinstance(body, dict):
        raise Rejected('object-required')
    keys = set(body)
    missing = sorted(set(required) - keys)
    unsupported = sorted(keys - set(required) - set(optional))
    if missing or unsupported:
        raise Rejected('invalid-fields', missing=missing, unsupported=unsupported)


def name(value, attr):
    if not isinstance(value, str) or re.fullmatch('[a-zA-Z0-9][._a-zA-Z0-9-]{0,63}', value) is None:
        raise Rejected('invalid-name', field=attr)
    return value


def number(value, attr, minimum=0, maximum=10**12):
    if type(value) is not int or not minimum <= value <= maximum:
        raise Rejected('invalid-number', field=attr)
    return value


def items(value, attr, upper=50000):
    if not isinstance(value, list) or len(value) > upper:
        raise Rejected('invalid-list', field=attr)
    return value


def unique_names(values, attr):
    names = [name(value, attr) for value in items(values, attr)]
    if len(names) != len(set(names)):
        raise Rejected('duplicate-name', field=attr)
    return names


def lookup(mapping, key, what):
    if key not in mapping:
        raise Rejected(f'unknown-{what}', id=key)
    return mapping[key]
