"""Minimal PasarGuard panel client: create a subscription and read its usage.

Errors carry a short code only, never the API key, URL or response body.
"""

import json
import re
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

GIB = 1024 ** 3


class PasarGuardError(RuntimeError):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class PanelUser:
    subscription_url: str
    used_bytes: int
    status: str = ''
    limit_bytes: int = 0
    expire: str | None = None
    current_bytes: int = 0
    hold_seconds: int = 0


class PasarGuardAPI:
    def __init__(self, base_url, api_key, group_ids, fetcher):
        parts = urlsplit(base_url)
        if parts.scheme != 'https' or not parts.hostname or parts.query or parts.fragment:
            raise ValueError('PASARGUARD_URL must be an https address')
        if not api_key or not api_key.isascii() or any(ch.isspace() for ch in api_key):
            raise ValueError('PASARGUARD_API_KEY is invalid')
        if not group_ids or any(type(g) is not int or g <= 0 for g in group_ids):
            raise ValueError('PASARGUARD_GROUP_IDS must list numeric group IDs')
        self.base = base_url.rstrip('/')
        self.api_key = api_key
        self.group_ids = list(group_ids)
        self.fetch = fetcher

    async def _call(self, method, path, body=None):
        options = {'method': method, 'redirect': 'manual',
                   'headers': {'X-Api-Key': self.api_key, 'Content-Type': 'application/json'}}
        if body is not None:
            options['body'] = json.dumps(body)
        try:
            response = await self.fetch(self.base + path, **options)
            status = response.status
            data = await response.json() if status in (200, 201) else None
        except Exception:
            raise PasarGuardError('unreachable') from None
        return status, data

    def _user(self, data):
        link = data.get('subscription_url') if isinstance(data, dict) else None
        if not isinstance(link, str) or not link:
            raise PasarGuardError('no_subscription_url')
        used = max(int(data.get('used_traffic') or 0), int(data.get('lifetime_used_traffic') or 0))
        # The panel returns a relative link when no subscription domain is configured.
        expire = data.get('expire')
        return PanelUser(urljoin(self.base + '/', link), used, str(data.get('status') or ''),
                         int(data.get('data_limit') or 0), expire if isinstance(expire, str) else None,
                         int(data.get('used_traffic') or 0), int(data.get('on_hold_expire_duration') or 0))

    async def _read(self, username):
        if not re.fullmatch(r'[A-Za-z0-9_@.-]{3,128}', username):
            raise PasarGuardError('invalid_username')
        return await self._call('GET', f'/api/user/{username}')

    async def get_user(self, username):
        status, data = await self._read(username)
        if status != 200:
            raise PasarGuardError(f'http_{status}')
        return self._user(data)

    async def create_user(self, username, volume_gb, duration_days, unlimited, owner, limit_bytes=None):
        """The timer starts on first use (on_hold).

        `owner` is stored in the note, so a taken name is reused only by the order
        that created it and never hands out another customer's subscription.
        """
        status, data = await self._call('POST', '/api/user', {
            'username': username,
            'status': 'on_hold',
            'on_hold_expire_duration': duration_days * 86400,
            'data_limit': limit_bytes if limit_bytes is not None else 0 if unlimited else volume_gb * GIB,
            'data_limit_reset_strategy': 'no_reset',
            'group_ids': self.group_ids,
            'note': owner,
        })
        if status == 409:
            status, data = await self._read(username)
            if status == 200 and data.get('note') == owner:
                return self._user(data)
            raise PasarGuardError('name_taken')
        if status not in (200, 201):
            raise PasarGuardError(f'http_{status}')
        return self._user(data)

    async def modify_user(self, username, changes):
        """Partial update; needs the users/update permission on the API key."""
        if not re.fullmatch(r'[A-Za-z0-9_@.-]{3,128}', username):
            raise PasarGuardError('invalid_username')
        status, data = await self._call('PUT', f'/api/user/{username}', changes)
        if status != 200:
            raise PasarGuardError(f'http_{status}')
        return self._user(data)
