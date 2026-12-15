"""Short-lived, candidate-entered Greenhouse application confirmation.

Only a nonce is stored in Redis. Publish the answer once to the waiting browser,
never to the task queue, draft, answer bank or application logs. A missing listener
or timeout is an uncertain send, never permission to open a second application.
"""

import secrets
import time

from fastapi import HTTPException

from src.core.config import settings

WAIT_SECONDS = 120
_DELIVER = """
if redis.call('GET', KEYS[1]) ~= ARGV[1] then return 0 end
redis.call('DEL', KEYS[1])
return redis.call('PUBLISH', KEYS[1] .. ':' .. ARGV[1], ARGV[2])
"""


def _client():
    # The customer API also imports the draft routes on cold start.
    import redis

    return redis.Redis.from_url(settings.redis_url, decode_responses=True, socket_timeout=2, socket_connect_timeout=2)


def _key(draft):
    if draft.status != "sending" or draft.portal not in ("greenhouse", "employer") or not draft.attempted_at:
        return None
    return f"apply:confirm:{draft.user_id}:{draft.id}:{draft.attempted_at.isoformat()}"


def pending(drafts):
    """One lookup for visible sends. Only the owned detail page exposes a nonce."""
    keys = {d.id: key for d in drafts if (key := _key(d))}
    if not keys:
        return {}
    from redis import RedisError

    try:
        with _client() as client:
            values = client.mget(list(keys.values()))
            return {i: value for i, value in zip(keys, values, strict=True) if value}
    except (RedisError, ValueError):
        return {}


def deliver(draft, payload):
    key = _key(draft)
    if key:
        from redis import RedisError

        try:
            with _client() as client:
                if client.eval(_DELIVER, 1, key, payload.challenge, payload.code) == 1:
                    return
        except (RedisError, ValueError):
            pass
    raise HTTPException(409, {"code": "CODE_CLOSED", "message": "The application is no longer waiting for a code."})


def provider(draft):
    key = _key(draft)

    def wait(_url, _email):
        nonce = secrets.token_hex(16)
        with _client() as client, client.pubsub() as channel:
            channel.subscribe(f"{key}:{nonce}")
            ack = channel.get_message(timeout=2)
            if not ack or ack["type"] != "subscribe" or not client.set(key, nonce, ex=WAIT_SECONDS, nx=True):
                return None
            end = time.monotonic() + WAIT_SECONDS
            while (remaining := end - time.monotonic()) > 0:
                message = channel.get_message(timeout=min(1, remaining))
                if message and message["type"] == "message":
                    return message["data"]
        return None

    return wait if key else None
