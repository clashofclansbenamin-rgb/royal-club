import os
import hmac
import json
import hashlib
from urllib.parse import parse_qsl
from datetime import datetime, timezone

BOT_TOKEN = os.getenv("BOT_TOKEN")


def validate_telegram_init_data(init_data: str):
    if not BOT_TOKEN or not init_data:
        return None

    try:
        parsed = dict(parse_qsl(init_data, keep_blank_values=True))
        received_hash = parsed.pop("hash", None)

        if not received_hash:
            return None

        auth_date = int(parsed.get("auth_date", "0"))

        now = int(datetime.now(timezone.utc).timestamp())

        if auth_date <= 0 or now - auth_date > 86400 or auth_date > now + 60:
            return None

        data_check_string = "\n".join(
            f"{key}={value}" for key, value in sorted(parsed.items())
        )

        secret_key = hmac.new(
            b"WebAppData",
            BOT_TOKEN.encode(),
            hashlib.sha256
        ).digest()

        calculated_hash = hmac.new(
            secret_key,
            data_check_string.encode(),
            hashlib.sha256
        ).hexdigest()

        if not hmac.compare_digest(calculated_hash, received_hash):
            return None

        user_data = json.loads(parsed.get("user", "{}"))

        if not isinstance(user_data, dict) or not user_data.get("id"):
            return None

        return user_data

    except (ValueError, TypeError, json.JSONDecodeError):
        return None
