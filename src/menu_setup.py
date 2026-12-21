"""Single-use maintenance authorization; unrelated to payments or deliveries."""
import hashlib
import re
from commands import register_commands
from access import admin_ids_from_env


async def configure_from_grant(request, env, telegram):
    token = request.headers.get('X-Menu-Setup-Token')
    if not isinstance(token, str) or not re.fullmatch(r'[A-Za-z0-9_-]{43}', token):
        return 403, {'error': 'forbidden'}
    digest = hashlib.sha256(token.encode('ascii')).hexdigest()
    result = await env.DB.prepare(
        "UPDATE menu_setup_jobs SET status='applying',claimed_at=CURRENT_TIMESTAMP "
        "WHERE token_digest=? AND status='pending' AND expires_at>unixepoch()"
    ).bind(digest).run()
    if result.meta.changes != 1:
        return 403, {'error': 'forbidden'}
    try:
        report = await register_commands(telegram, admin_ids_from_env(env))
        await env.DB.prepare(
            "UPDATE menu_setup_jobs SET status='complete',finished_at=CURRENT_TIMESTAMP WHERE token_digest=? AND status='applying'"
        ).bind(digest).run()
    except Exception:
        await env.DB.prepare(
            "UPDATE menu_setup_jobs SET status='needs_review',finished_at=CURRENT_TIMESTAMP WHERE token_digest=? AND status='applying'"
        ).bind(digest).run()
        return 503, {'error': 'menu_setup_failed'}
    return 200, report
