"""Persistent, source-bound manual renewal requests."""
from uuid import uuid4

import discounts


class RenewalStore:
    async def renewal_for_source(self, callback_id, buyer_id):
        return await self.db.prepare(
            'SELECT * FROM renewals WHERE source_callback_id=? AND buyer_id=?'
        ).bind(callback_id,buyer_id).first()

    async def open_renewal(self, order_id):
        return await self.db.prepare(
            "SELECT * FROM renewals WHERE order_id=? AND status IN ('awaiting_receipt','pending_review','payment_verified') LIMIT 1"
        ).bind(order_id).first()

    async def latest_renewal(self, order_id):
        return await self.db.prepare(
            'SELECT * FROM renewals WHERE order_id=? ORDER BY created_at DESC,rowid DESC LIMIT 1'
        ).bind(order_id).first()

    async def get_renewal(self, renewal_id):
        return await self.db.prepare('SELECT * FROM renewals WHERE id=?').bind(renewal_id).first()

    async def create_renewal(self, order_id, buyer_id, callback_id, wallet=False):
        renewal_id=uuid4().hex.upper()
        plan=await self.db.prepare('SELECT p.price_toman FROM orders o JOIN plans p ON p.id=o.plan_id '
                                   'WHERE o.id=? AND o.buyer_id=?').bind(order_id,buyer_id).first()
        if plan and not await self.open_renewal(order_id):
            await discounts.reserve(self,renewal_id,buyer_id,plan['price_toman'],wallet)
        result=await self.db.prepare(
            'INSERT OR IGNORE INTO renewals(id,order_id,buyer_id,amount_toman,duration_days,volume_gb,source_callback_id) '
            'SELECT ?,o.id,o.buyer_id,' + discounts.priced('p.price_toman') + ',p.duration_days,p.volume_gb,? '
            'FROM orders o JOIN plans p ON p.id=o.plan_id '
            "WHERE o.id=? AND o.buyer_id=? AND o.status='delivered' AND p.active=1"
        ).bind(renewal_id,renewal_id,callback_id,order_id,buyer_id).run()
        if result.meta.changes:
            await discounts.consume(self,renewal_id,buyer_id)
        renewal=await self.renewal_for_source(callback_id,buyer_id)
        if renewal is None:
            renewal=await self.open_renewal(order_id)
        return renewal,result.meta.changes>0

    async def select_renewal_receipt(self, renewal_id, buyer_id):
        renewal=await self.get_renewal(renewal_id)
        if not renewal or renewal['buyer_id']!=buyer_id or renewal['status'] not in ('awaiting_receipt','pending_review'):
            return None
        await self.db.prepare(
            'INSERT INTO renewal_receipt_inputs(user_id,renewal_id) VALUES(?,?) '
            'ON CONFLICT(user_id) DO UPDATE SET renewal_id=excluded.renewal_id'
        ).bind(buyer_id,renewal_id).run()
        return renewal

    async def renewal_receipt_source(self, buyer_id, message_id):
        return await self.db.prepare(
            "SELECT r.* FROM renewals r JOIN payment_receipt_history h ON h.payment_id=r.id "
            "WHERE h.kind='renewal' AND h.buyer_id=? AND h.message_id=? AND r.buyer_id=?"
        ).bind(buyer_id,message_id,buyer_id).first()

    async def attach_renewal_receipt(self, buyer_id, message_id, file_id):
        result=await self.db.prepare(
            "UPDATE renewals SET receipt_file_id=?,receipt_message_id=?,status='pending_review',approval_prompted_at=NULL "
            "WHERE buyer_id=? AND status IN ('awaiting_receipt','pending_review') "
            'AND id=(SELECT renewal_id FROM renewal_receipt_inputs WHERE user_id=?) '
            'AND ? > COALESCE(receipt_message_id,0) '
            'AND NOT EXISTS(SELECT 1 FROM payment_receipt_history WHERE buyer_id=? AND message_id=?)'
        ).bind(file_id,message_id,buyer_id,buyer_id,message_id,buyer_id,message_id).run()
        renewal=await self.renewal_receipt_source(buyer_id,message_id)
        if renewal:
            await self.db.prepare(
                'DELETE FROM renewal_receipt_inputs WHERE user_id=? AND renewal_id=?'
            ).bind(buyer_id,renewal['id']).run()
        return renewal,result.meta.changes>0

    async def renewal_admin_list(self, page=0):
        result=await self.db.prepare(
            "SELECT * FROM renewals WHERE status IN ('awaiting_receipt','pending_review','payment_verified') "
            'ORDER BY created_at,rowid LIMIT 6 OFFSET ?'
        ).bind(page*5).run()
        return result.results

    async def prompt_renewal_payment(self, renewal_id):
        await self.db.prepare(
            'UPDATE renewals SET approval_prompted_at=CURRENT_TIMESTAMP '
            "WHERE id=? AND status='pending_review' AND approval_prompted_at IS NULL"
        ).bind(renewal_id).run()

    async def review_renewal_payment(self, renewal_id, admin_id, decision):
        if decision not in ('payment_verified','rejected'):
            raise ValueError('Invalid renewal decision')
        guard=' AND approval_prompted_at IS NOT NULL' if decision=='payment_verified' else ''
        result=await self.db.prepare(
            'UPDATE renewals SET status=?,reviewed_by=?,payment_verified_at=CASE WHEN ?=? '
            'THEN CURRENT_TIMESTAMP ELSE payment_verified_at END '
            "WHERE id=? AND status='pending_review' AND receipt_file_id IS NOT NULL"+guard
        ).bind(decision,admin_id,decision,'payment_verified',renewal_id).run()
        return await self.get_renewal(renewal_id),result.meta.changes>0

    async def prompt_renewal_completion(self, renewal_id):
        await self.db.prepare(
            'UPDATE renewals SET completion_prompted_at=CURRENT_TIMESTAMP '
            "WHERE id=? AND status='payment_verified' AND completion_prompted_at IS NULL"
        ).bind(renewal_id).run()

    async def complete_renewal(self, renewal_id, admin_id):
        result=await self.db.prepare(
            "UPDATE renewals SET status='completed',completed_by=?,completed_at=CURRENT_TIMESTAMP "
            "WHERE id=? AND status='payment_verified' AND completion_prompted_at IS NOT NULL"
        ).bind(admin_id,renewal_id).run()
        return await self.get_renewal(renewal_id),result.meta.changes>0
