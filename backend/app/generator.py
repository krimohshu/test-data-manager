"""Field-spec driven data generator built on Faker.

A template is a dict of field name -> spec. Supported spec types:

  {"type": "faker", "provider": "email"}                 any Faker provider (first_name, iban, address...)
  {"type": "pattern", "pattern": "ACC-####-??"}          # = digit, ? = letter
  {"type": "enum", "values": ["GOLD", "SILVER"]}         random choice
  {"type": "int", "min": 1, "max": 100}
  {"type": "float", "min": 0, "max": 999.99, "precision": 2}
  {"type": "bool"}
  {"type": "uuid"}
  {"type": "date", "start": "-30y", "end": "-18y"}       Faker relative dates, ISO output
  {"type": "const", "value": "anything"}
  {"type": "object", "fields": {...}}                    nested object
  {"type": "list", "of": {...spec...}, "min": 1, "max": 3}

Any field can also be given as a plain value (string/number/bool) which is used as a constant.
"""
from __future__ import annotations

import random
import uuid
from typing import Any

from faker import Faker

SUPPORTED_TYPES = ["faker", "pattern", "enum", "int", "float", "bool", "uuid", "date", "const", "object", "list"]

COMMON_FAKER_PROVIDERS = [
    "first_name", "last_name", "name", "email", "safe_email", "user_name", "password",
    "phone_number", "street_address", "city", "postcode", "country", "country_code",
    "company", "job", "iban", "bban", "credit_card_number", "credit_card_expire",
    "currency_code", "url", "ipv4", "sentence", "paragraph", "word", "uuid4",
]


class GeneratorError(ValueError):
    pass


class DataGenerator:
    def __init__(self, locale: str = "en_GB", seed: int | None = None):
        self.fake = Faker(locale)
        self.rand = random.Random(seed)
        if seed is not None:
            self.fake.seed_instance(seed)

    def generate(self, fields: dict[str, Any], overrides: dict[str, Any] | None = None) -> dict[str, Any]:
        record = {name: self._value(spec, name) for name, spec in fields.items()}
        if overrides:
            _deep_merge(record, overrides)
        return record

    def _value(self, spec: Any, path: str) -> Any:
        if not isinstance(spec, dict) or "type" not in spec:
            return spec  # plain constant
        t = spec["type"]
        try:
            if t == "faker":
                provider = getattr(self.fake, spec["provider"])
                value = provider(**spec.get("args", {}))
                return value if isinstance(value, (str, int, float, bool, list, dict)) or value is None else str(value)
            if t == "pattern":
                return self.fake.bothify(spec["pattern"])
            if t == "enum":
                return self.rand.choice(spec["values"])
            if t == "int":
                return self.rand.randint(int(spec.get("min", 0)), int(spec.get("max", 1000)))
            if t == "float":
                return round(self.rand.uniform(spec.get("min", 0), spec.get("max", 1000)), spec.get("precision", 2))
            if t == "bool":
                return self.rand.random() < spec.get("probability", 0.5)
            if t == "uuid":
                return str(uuid.UUID(int=self.rand.getrandbits(128), version=4))
            if t == "date":
                d = self.fake.date_between(start_date=spec.get("start", "-1y"), end_date=spec.get("end", "today"))
                return d.isoformat()
            if t == "const":
                return spec.get("value")
            if t == "object":
                return {k: self._value(v, f"{path}.{k}") for k, v in spec.get("fields", {}).items()}
            if t == "list":
                n = self.rand.randint(int(spec.get("min", 1)), int(spec.get("max", 3)))
                return [self._value(spec["of"], f"{path}[{i}]") for i in range(n)]
        except (KeyError, AttributeError, TypeError, ValueError) as exc:
            raise GeneratorError(f"Invalid spec for field '{path}': {exc}") from exc
        raise GeneratorError(f"Unknown type '{t}' for field '{path}'. Supported: {SUPPORTED_TYPES}")


def validate_fields(fields: dict[str, Any]) -> None:
    """Fail fast on a bad template by generating one throwaway record."""
    if not isinstance(fields, dict) or not fields:
        raise GeneratorError("Template 'fields' must be a non-empty object")
    DataGenerator(seed=1).generate(fields)


def _deep_merge(target: dict, patch: dict) -> None:
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(target.get(k), dict):
            _deep_merge(target[k], v)
        else:
            target[k] = v
