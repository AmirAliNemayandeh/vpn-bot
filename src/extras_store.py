"""Records for usage warnings, automatic renewal and free trials."""


class ExtrasStore:
    async def claim_alert(self, order_id, kind, period):
        result = await self.db.prepare(
            'INSERT OR IGNORE INTO usage_alerts(order_id,kind,period) VALUES(?,?,?)'
        ).bind(order_id, kind, period).run()
        return result.meta.changes > 0

    async def renewal_target(self, renewal_id):
        return await self.db.prepare('SELECT * FROM renewal_targets WHERE renewal_id=?').bind(renewal_id).first()

    async def save_renewal_target(self, renewal_id, limit_bytes, expire, hold_seconds):
        await self.db.prepare(
            'INSERT OR IGNORE INTO renewal_targets(renewal_id,limit_bytes,expire,hold_seconds) VALUES(?,?,?,?)'
        ).bind(renewal_id, limit_bytes, expire, hold_seconds).run()

    async def mark_renewal_applied(self, renewal_id):
        await self.db.prepare(
            'UPDATE renewal_targets SET applied_at=CURRENT_TIMESTAMP WHERE renewal_id=?'
        ).bind(renewal_id).run()

    async def claim_trial(self, user_id, username):
        result = await self.db.prepare(
            'INSERT OR IGNORE INTO trial_accounts(user_id,username) VALUES(?,?)'
        ).bind(user_id, username).run()
        return result.meta.changes > 0

    async def has_trial(self, user_id):
        return await self.db.prepare('SELECT 1 AS found FROM trial_accounts WHERE user_id=?').bind(user_id).first() is not None

    async def release_trial(self, user_id):
        await self.db.prepare('DELETE FROM trial_accounts WHERE user_id=?').bind(user_id).run()

    async def trials_to_sync(self, limit):
        result = await self.db.prepare(
            "SELECT user_id,username FROM trial_accounts WHERE created_at>datetime('now','-7 days') "
            'ORDER BY synced_at,rowid LIMIT ?'
        ).bind(limit).run()
        return result.results

    async def save_trial_usage(self, user_id, used_bytes):
        await self.db.prepare(
            'UPDATE trial_accounts SET used_bytes=MAX(used_bytes,?),synced_at=CURRENT_TIMESTAMP WHERE user_id=?'
        ).bind(used_bytes, user_id).run()
