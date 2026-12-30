"""Durable naming and explicit receipt context. Source IDs protect replays."""
from uuid import uuid4


class OrderInputStore:
    async def find_order(self, ref, buyer_id=None):
        extra=' AND buyer_id=?' if buyer_id is not None else ''
        args=(ref,ref.upper()) + ((buyer_id,) if buyer_id is not None else ())
        row=await self.db.prepare('SELECT * FROM orders WHERE (id=? OR public_code=?)'+extra+' LIMIT 1').bind(*args).first()
        if row is None and buyer_id is not None:
            from order_names import clean_name
            try:
                _,key=clean_name(ref)
            except ValueError:
                return None
            row=await self.db.prepare('SELECT * FROM orders WHERE buyer_id=? AND display_name_key=?').bind(buyer_id,key).first()
        return row

    async def awaiting_receipts(self, buyer_id, page=0):
        result=await self.db.prepare(
            "SELECT * FROM orders WHERE buyer_id=? AND status='awaiting_receipt' AND cancelled_at IS NULL "
            "ORDER BY created_at DESC,rowid DESC LIMIT 6 OFFSET ?"
        ).bind(buyer_id,page*5).run()
        return result.results

    async def receipt_order(self, buyer_id, message_id):
        return await self.db.prepare(
            "SELECT o.* FROM orders o JOIN payment_receipt_history h ON h.payment_id=o.id "
            "WHERE h.kind='order' AND h.buyer_id=? AND h.message_id=? AND o.buyer_id=?"
        ).bind(buyer_id,message_id,buyer_id).first()

    async def receipt_history_source(self, buyer_id, message_id):
        return await self.db.prepare(
            'SELECT kind FROM payment_receipt_history WHERE buyer_id=? AND message_id=?'
        ).bind(buyer_id,message_id).first()

    async def get_receipt_input(self, user_id):
        return await self.db.prepare('SELECT order_id FROM receipt_inputs WHERE user_id=?').bind(user_id).first()

    async def set_receipt_input(self, user_id, order_id):
        result=await self.db.prepare(
            "INSERT INTO receipt_inputs(user_id,order_id) SELECT ?,id FROM orders WHERE id=? AND buyer_id=? "
            "AND status IN ('awaiting_receipt','pending_review') AND cancelled_at IS NULL "
            "ON CONFLICT(user_id) DO UPDATE SET order_id=excluded.order_id"
        ).bind(user_id,order_id,user_id).run()
        return result.meta.changes>0

    async def save_receipt_upload(self, user_id, message_id, file_id):
        token=uuid4().hex[:16]
        result=await self.db.prepare('INSERT OR IGNORE INTO receipt_uploads(token,buyer_id,message_id,file_id) VALUES(?,?,?,?)').bind(token,user_id,message_id,file_id).run()
        row=await self.db.prepare('SELECT * FROM receipt_uploads WHERE buyer_id=? AND message_id=?').bind(user_id,message_id).first()
        return row,result.meta.changes>0

    async def get_receipt_upload(self, token, user_id):
        return await self.db.prepare('SELECT * FROM receipt_uploads WHERE token=? AND buyer_id=?').bind(token,user_id).first()

    async def receipt_upload_source(self,user_id,message_id):
        return await self.db.prepare('SELECT * FROM receipt_uploads WHERE buyer_id=? AND message_id=?').bind(user_id,message_id).first()

    async def purchase_draft(self, draft_id, user_id):
        return await self.db.prepare('SELECT * FROM purchase_drafts WHERE id=? AND buyer_id=?').bind(draft_id,user_id).first()

    async def new_purchase_draft(self, user_id, plan_id, callback_id, bot_message_id,
                                 payment_method='card', custom_token=None):
        if payment_method not in ('card','wallet'):
            raise ValueError('Invalid payment method')
        draft_id=uuid4().hex.upper()
        for _ in range(3):
            insert=self.db.prepare(
                'INSERT OR IGNORE INTO purchase_drafts(id,buyer_id,plan_id,source_callback_id,public_code,bot_message_id,payment_method,custom_token) '
                "SELECT ?,?,id,?,?,?,?,? FROM plans WHERE id=? AND active=1 AND ("
                "(category!='custom' AND ? IS NULL AND (?=1 OR EXISTS "
                "(SELECT 1 FROM inventory_items WHERE plan_id=plans.id AND status='available'))) "
                "OR (category='custom' AND EXISTS (SELECT 1 FROM custom_plan_inputs "
                "WHERE user_id=? AND token=? AND volume_gb=plans.volume_gb)))"
            ).bind(draft_id,user_id,callback_id,'S'+uuid4().hex[:8].upper(),bot_message_id,payment_method,
                   custom_token,plan_id,custom_token,int(self.auto_provision),user_id,custom_token)
            if custom_token is None:
                result=await insert.run()
            else:
                result, _, _ = await self.db.batch([
                    insert,
                    self.db.prepare(
                        'INSERT INTO purchase_inputs(user_id,draft_id) SELECT buyer_id,id FROM purchase_drafts '
                        'WHERE id=? AND EXISTS (SELECT 1 FROM custom_plan_inputs '
                        'WHERE user_id=purchase_drafts.buyer_id AND token=purchase_drafts.custom_token) '
                        'ON CONFLICT(user_id) DO UPDATE SET draft_id=excluded.draft_id'
                    ).bind(draft_id),
                    self.db.prepare(
                        'DELETE FROM custom_plan_inputs WHERE user_id=? AND token=? '
                        'AND EXISTS (SELECT 1 FROM purchase_drafts WHERE id=? AND custom_token=?)'
                    ).bind(user_id,custom_token,draft_id,custom_token),
                ])
            draft=await self.db.prepare('SELECT * FROM purchase_drafts WHERE source_callback_id=? AND buyer_id=?').bind(callback_id,user_id).first()
            if draft or await self.get_plan(plan_id) is None:
                return draft,result.meta.changes>0
            if custom_token is not None and not await self.db.prepare(
                'SELECT 1 FROM custom_plan_inputs WHERE user_id=? AND token=?'
            ).bind(user_id,custom_token).first():
                break
        return None,False

    async def start_custom_plan(self, user_id, token, bot_message_id):
        await self.db.prepare(
            'INSERT INTO custom_plan_inputs(user_id,token,bot_message_id) VALUES(?,?,?) '
            'ON CONFLICT(user_id) DO UPDATE SET token=excluded.token,bot_message_id=excluded.bot_message_id,'
            'volume_gb=NULL,source_message_id=NULL'
        ).bind(user_id,token,bot_message_id).run()

    async def custom_plan_input(self, user_id):
        return await self.db.prepare('SELECT * FROM custom_plan_inputs WHERE user_id=?').bind(user_id).first()

    async def custom_volume_seen(self, user_id, message_id):
        return await self.db.prepare(
            'SELECT 1 FROM support_input_actions WHERE source_key=?'
        ).bind(f'custom-volume:{user_id}:{message_id}').first()

    async def submit_custom_volume(self, user_id, token, message_id, volume_gb):
        source = f'custom-volume:{user_id}:{message_id}'
        updated, _ = await self.db.batch([
            self.db.prepare(
                'UPDATE custom_plan_inputs SET volume_gb=?,source_message_id=? '
                'WHERE user_id=? AND token=? AND volume_gb IS NULL '
                'AND NOT EXISTS (SELECT 1 FROM support_input_actions WHERE source_key=?)'
            ).bind(volume_gb,message_id,user_id,token,source),
            self.db.prepare(
                'INSERT OR IGNORE INTO support_input_actions(source_key) '
                'SELECT ? FROM custom_plan_inputs WHERE user_id=? AND token=? AND source_message_id=?'
            ).bind(source,user_id,token,message_id),
        ])
        return updated.meta.changes > 0

    async def ensure_custom_plan(self, plan_id, name, price_toman, duration_days, volume_gb):
        await self.db.prepare(
            "INSERT INTO plans(id,name,price_toman,duration_days,volume_gb,category) VALUES(?,?,?,?,?,'custom') "
            "ON CONFLICT(id) DO NOTHING"
        ).bind(plan_id,name,price_toman,duration_days,volume_gb).run()

    async def set_purchase_input(self, user_id, draft_id):
        await self.db.prepare('INSERT INTO purchase_inputs(user_id,draft_id) VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET draft_id=excluded.draft_id').bind(user_id,draft_id).run()

    async def get_purchase_input(self, user_id):
        return await self.db.prepare('SELECT draft_id FROM purchase_inputs WHERE user_id=?').bind(user_id).first()

    async def purchase_submission(self, user_id, message_id):
        return await self.db.prepare('SELECT * FROM purchase_submissions WHERE buyer_id=? AND source_message_id=?').bind(user_id,message_id).first()

    async def save_purchase_submission(self, user_id, message_id, draft_id, name, key):
        await self.db.prepare(
            'INSERT OR IGNORE INTO purchase_submissions(buyer_id,source_message_id,draft_id,display_name,name_key) '
            'SELECT ?,?,?,?,? WHERE EXISTS(SELECT 1 FROM purchase_inputs WHERE user_id=? AND draft_id=?)'
        ).bind(user_id,message_id,draft_id,name,key,user_id,draft_id).run()
        return await self.purchase_submission(user_id,message_id)

    async def clear_purchase_input(self, user_id, draft_id):
        result=await self.db.prepare('DELETE FROM purchase_inputs WHERE user_id=? AND draft_id=?').bind(user_id,draft_id).run()
        return result.meta.changes>0

    async def exit_stock(self, admin_id, session_id):
        result=await self.db.prepare('DELETE FROM admin_stock_input WHERE admin_id=? AND session_id=?').bind(admin_id,session_id).run()
        return result.meta.changes>0

    async def stock_upload_source(self, admin_id, message_id):
        return await self.db.prepare('SELECT plan_id FROM stock_uploads WHERE admin_id=? AND message_id=?').bind(admin_id,message_id).first()

    async def claim_stock_upload(self, admin_id, message_id, plan_id, session_id):
        result=await self.db.prepare('INSERT OR IGNORE INTO stock_uploads(admin_id,message_id,plan_id,session_id) VALUES(?,?,?,?)').bind(admin_id,message_id,plan_id,session_id).run()
        return result.meta.changes>0
