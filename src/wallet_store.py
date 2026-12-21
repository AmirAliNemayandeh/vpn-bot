"""Referral attribution and ledger-backed wallet operations."""
from uuid import uuid4


class WalletStore:
    async def register_referral(self, user_id, inviter_id):
        if type(inviter_id) is not int or inviter_id <= 0 or inviter_id == user_id:
            await self.insert_user(user_id)
            return None
        result = await self.db.prepare(
            'INSERT OR IGNORE INTO users(telegram_user_id,referred_by) '
            'SELECT ?,telegram_user_id FROM users WHERE telegram_user_id=? AND telegram_user_id<>?'
        ).bind(user_id, inviter_id, user_id).run()
        if result.meta.changes:
            return inviter_id
        await self.insert_user(user_id)
        return None

    async def claim_referral_notice(self, user_id, inviter_id):
        result = await self.db.prepare(
            'UPDATE users SET referral_notified_at=CURRENT_TIMESTAMP '
            'WHERE telegram_user_id=? AND referred_by=? AND referral_notified_at IS NULL'
        ).bind(user_id, inviter_id).run()
        return result.meta.changes > 0

    async def referral_stats(self, user_id, page=0):
        result = await self.db.prepare(
            'SELECT u.telegram_user_id, u.created_at, '
            'COALESCE((SELECT SUM(t.amount_toman) FROM wallet_transactions t '
            "JOIN orders o ON o.id=t.source_id WHERE t.kind='referral' "
            'AND t.user_id=? AND o.buyer_id=u.telegram_user_id),0) + '
            'COALESCE((SELECT SUM(t.amount_toman) FROM wallet_transactions t '
            "JOIN renewals r ON t.source_id='renew:'||r.id WHERE t.kind='referral' "
            'AND t.user_id=? AND r.buyer_id=u.telegram_user_id),0) AS earned_toman '
            'FROM users u WHERE u.referred_by=? '
            'ORDER BY u.created_at DESC,u.telegram_user_id DESC LIMIT 11 OFFSET ?'
        ).bind(user_id, user_id, user_id, page*10).run()
        return result.results

    async def referral_total(self, user_id):
        return await self.db.prepare(
            "SELECT COUNT(*) AS members,COALESCE((SELECT SUM(amount_toman) FROM wallet_transactions "
            "WHERE user_id=? AND kind='referral'),0) AS earned_toman FROM users WHERE referred_by=?"
        ).bind(user_id, user_id).first()

    async def wallet_balance(self, user_id):
        row = await self.db.prepare(
            'SELECT balance_toman FROM wallet_accounts WHERE user_id=?'
        ).bind(user_id).first()
        return row['balance_toman'] if row else 0

    async def open_topup(self, user_id):
        return await self.db.prepare(
            "SELECT * FROM wallet_topups WHERE user_id=? AND status IN ('draft','awaiting_receipt','pending_review') LIMIT 1"
        ).bind(user_id).first()

    async def begin_wallet_amount(self, user_id):
        await self.db.prepare('INSERT OR IGNORE INTO wallet_amount_inputs(user_id) VALUES(?)').bind(user_id).run()

    async def wallet_amount_input(self, user_id):
        return await self.db.prepare('SELECT * FROM wallet_amount_inputs WHERE user_id=?').bind(user_id).first()

    async def save_topup_amount(self, user_id, message_id, amount):
        await self.db.prepare(
            'INSERT OR IGNORE INTO wallet_topups(id,user_id,amount_toman,source_message_id) '
            'SELECT ?,?,?,? WHERE EXISTS(SELECT 1 FROM wallet_amount_inputs WHERE user_id=?)'
        ).bind(uuid4().hex.upper(),user_id,amount,message_id,user_id).run()
        topup = await self.db.prepare(
            'SELECT * FROM wallet_topups WHERE user_id=? AND source_message_id=?'
        ).bind(user_id,message_id).first()
        if topup:
            await self.db.prepare('DELETE FROM wallet_amount_inputs WHERE user_id=?').bind(user_id).run()
        return topup

    async def get_topup(self, topup_id):
        return await self.db.prepare('SELECT * FROM wallet_topups WHERE id=?').bind(topup_id).first()

    async def cancel_topup_draft(self, topup_id, user_id):
        result=await self.db.prepare(
            "UPDATE wallet_topups SET status='cancelled' WHERE id=? AND user_id=? AND status='draft'"
        ).bind(topup_id,user_id).run()
        return result.meta.changes>0

    async def confirm_topup(self, topup_id, user_id):
        await self.db.prepare(
            "UPDATE wallet_topups SET status='awaiting_receipt' WHERE id=? AND user_id=? AND status='draft'"
        ).bind(topup_id,user_id).run()
        topup=await self.get_topup(topup_id)
        if topup and topup['user_id']==user_id and topup['status']=='awaiting_receipt':
            await self.db.prepare(
                'INSERT INTO wallet_receipt_inputs(user_id,topup_id) VALUES(?,?) '
                'ON CONFLICT(user_id) DO UPDATE SET topup_id=excluded.topup_id'
            ).bind(user_id,topup_id).run()
        return topup if topup and topup['user_id']==user_id else None

    async def select_topup_receipt(self, topup_id, user_id):
        topup=await self.get_topup(topup_id)
        if not topup or topup['user_id']!=user_id or topup['status'] not in ('awaiting_receipt','pending_review'):
            return None
        await self.db.prepare(
            'INSERT INTO wallet_receipt_inputs(user_id,topup_id) VALUES(?,?) '
            'ON CONFLICT(user_id) DO UPDATE SET topup_id=excluded.topup_id'
        ).bind(user_id,topup_id).run()
        return topup

    async def topup_receipt_source(self, user_id, message_id):
        return await self.db.prepare(
            "SELECT t.* FROM wallet_topups t JOIN payment_receipt_history h ON h.payment_id=t.id "
            "WHERE h.kind='wallet' AND h.buyer_id=? AND h.message_id=? AND t.user_id=?"
        ).bind(user_id,message_id,user_id).first()

    async def attach_topup_receipt(self, user_id, message_id, file_id):
        result=await self.db.prepare(
            "UPDATE wallet_topups SET receipt_file_id=?,receipt_message_id=?,status='pending_review',approval_prompted_at=NULL "
            "WHERE user_id=? AND status IN ('awaiting_receipt','pending_review') "
            'AND id=(SELECT topup_id FROM wallet_receipt_inputs WHERE user_id=?) '
            'AND ? > COALESCE(receipt_message_id,0) '
            'AND NOT EXISTS(SELECT 1 FROM payment_receipt_history WHERE buyer_id=? AND message_id=?)'
        ).bind(file_id,message_id,user_id,user_id,message_id,user_id,message_id).run()
        topup=await self.topup_receipt_source(user_id,message_id)
        if topup:
            await self.db.prepare('DELETE FROM wallet_receipt_inputs WHERE user_id=? AND topup_id=?').bind(user_id,topup['id']).run()
        return topup,result.meta.changes>0

    async def pending_topups(self, page=0):
        result=await self.db.prepare(
            "SELECT * FROM wallet_topups WHERE status='pending_review' ORDER BY created_at,rowid LIMIT 11 OFFSET ?"
        ).bind(page*10).run()
        return result.results

    async def prompt_topup_approval(self, topup_id):
        await self.db.prepare(
            "UPDATE wallet_topups SET approval_prompted_at=CURRENT_TIMESTAMP "
            "WHERE id=? AND status='pending_review' AND approval_prompted_at IS NULL"
        ).bind(topup_id).run()

    async def review_topup(self, topup_id, admin_id, decision):
        if decision not in ('approved','rejected'):
            raise ValueError('Invalid top-up decision')
        guard=' AND approval_prompted_at IS NOT NULL' if decision=='approved' else ''
        result=await self.db.prepare(
            'UPDATE wallet_topups SET status=?,reviewed_by=?,reviewed_at=CURRENT_TIMESTAMP '
            "WHERE id=? AND status='pending_review' AND receipt_file_id IS NOT NULL"+guard
        ).bind(decision,admin_id,topup_id).run()
        return await self.get_topup(topup_id),result.meta.changes>0
