"""Income, cost and settlement records, plus panel-provisioned delivery."""
from uuid import uuid4

GIB = 1024 ** 3


class AccountingStore:
    async def accounting_report(self, cost_per_gb):
        row = await self.db.prepare(
            "SELECT "
            "(SELECT COALESCE(SUM(amount_toman),0) FROM orders WHERE payment_method='card' "
            " AND status IN ('approved','delivery_started','delivered')) AS order_income,"
            "(SELECT COALESCE(SUM(amount_toman),0) FROM renewals "
            " WHERE status IN ('payment_verified','completed') AND NOT EXISTS (SELECT 1 FROM wallet_transactions w "
            " WHERE w.kind='purchase' AND w.source_id='renew:'||renewals.id)) AS renewal_income,"
            "(SELECT COALESCE(SUM(amount_toman),0) FROM wallet_topups WHERE status='approved') AS topup_income,"
            "(SELECT COALESCE(SUM(kept_toman),0) FROM revocations WHERE restored_at IS NULL) AS revoked_income,"
            "(SELECT COALESCE(SUM(balance_toman),0) FROM wallet_accounts) AS wallet_unspent,"
            "(SELECT COALESCE(SUM(used_bytes),0) FROM panel_clients)"
            " + (SELECT COALESCE(SUM(used_bytes),0) FROM trial_accounts "
            " WHERE username NOT IN (SELECT username FROM panel_clients)) AS used_bytes,"
            "(SELECT COUNT(*) FROM panel_clients) AS clients,"
            "(SELECT MIN(synced_at) FROM panel_clients) AS oldest_sync,"
            "(SELECT COALESCE(SUM(amount_toman),0) FROM accounting_entries "
            " WHERE kind='expense' AND voided_at IS NULL) AS expenses,"
            "(SELECT COALESCE(SUM(amount_toman),0) FROM accounting_entries "
            " WHERE kind='settlement' AND voided_at IS NULL) AS settled"
        ).first()
        report = dict(row)
        report['income'] = report['order_income'] + report['revoked_income'] + report['renewal_income'] + report['topup_income']
        report['traffic_cost'] = report['used_bytes'] * cost_per_gb // GIB
        report['profit'] = report['income'] - report['traffic_cost'] - report['expenses']
        report['partner_share'] = report['profit'] // 2
        report['pending'] = report['partner_share'] - report['settled']
        return report

    async def set_accounting_input(self, admin_id, kind):
        await self.db.prepare(
            'INSERT INTO accounting_inputs(admin_id,kind) VALUES(?,?) '
            'ON CONFLICT(admin_id) DO UPDATE SET kind=excluded.kind'
        ).bind(admin_id, kind).run()

    async def get_accounting_input(self, admin_id):
        return await self.db.prepare('SELECT kind FROM accounting_inputs WHERE admin_id=?').bind(admin_id).first()

    async def clear_accounting_input(self, admin_id):
        await self.db.prepare('DELETE FROM accounting_inputs WHERE admin_id=?').bind(admin_id).run()

    async def accounting_source(self, admin_id, message_id):
        return await self.db.prepare(
            'SELECT id FROM accounting_entries WHERE created_by=? AND source_message_id=?'
        ).bind(admin_id, message_id).first()

    async def add_accounting_entry(self, admin_id, message_id, kind, amount, title):
        entry_id = uuid4().hex.upper()
        await self.db.prepare(
            'INSERT OR IGNORE INTO accounting_entries(id,kind,amount_toman,title,created_by,source_message_id) '
            'VALUES(?,?,?,?,?,?)'
        ).bind(entry_id, kind, amount, title, admin_id, message_id).run()
        await self.clear_accounting_input(admin_id)
        return entry_id

    async def accounting_entries(self, page=0):
        result = await self.db.prepare(
            'SELECT * FROM accounting_entries ORDER BY created_at DESC,rowid DESC LIMIT 6 OFFSET ?'
        ).bind(page * 5).run()
        return result.results

    async def void_accounting_entry(self, entry_id, admin_id):
        result = await self.db.prepare(
            'UPDATE accounting_entries SET voided_at=CURRENT_TIMESTAMP,voided_by=? '
            'WHERE id=? AND voided_at IS NULL'
        ).bind(admin_id, entry_id).run()
        return result.meta.changes > 0

    async def panel_client(self, order_id):
        return await self.db.prepare('SELECT username FROM panel_clients WHERE order_id=?').bind(order_id).first()

    async def panel_clients_to_sync(self, limit):
        result = await self.db.prepare(
            'SELECT order_id,username FROM panel_clients ORDER BY synced_at,order_id LIMIT ?'
        ).bind(limit).run()
        return result.results

    async def save_panel_usage(self, order_id, used_bytes):
        # Usage never goes down: a panel reset must not erase traffic already paid for.
        await self.db.prepare(
            'UPDATE panel_clients SET used_bytes=MAX(used_bytes,?),synced_at=CURRENT_TIMESTAMP WHERE order_id=?'
        ).bind(used_bytes, order_id).run()

    async def attach_panel_link(self, order_id, username, item_id, sealed, admin_id):
        """Atomically assign a freshly created panel link to its own order."""
        ready = ("status='approved' AND (reviewed_by IS NOT NULL OR payment_method='wallet') "
                 "AND fulfillment_status IN ('none','awaiting_inventory') "
                 "AND NOT EXISTS (SELECT 1 FROM inventory_items WHERE order_id=orders.id)")
        results = await self.db.batch([
            self.db.prepare(
                'INSERT INTO inventory_items(id,plan_id,fingerprint,nonce_b64,ciphertext_b64,status,'
                'order_id,created_by,assigned_at) '
                "SELECT ?,plan_id,?,?,?,'assigned',id,?,CURRENT_TIMESTAMP FROM orders WHERE id=? AND " + ready
            ).bind(item_id, sealed.fingerprint, sealed.nonce_b64, sealed.ciphertext_b64, admin_id, order_id),
            self.db.prepare(
                "UPDATE orders SET status='delivery_started',fulfillment_status='reserved',"
                "delivery_source='inventory',delivery_started_at=CURRENT_TIMESTAMP,delivered_by=reviewed_by "
                "WHERE id=? AND status='approved' AND EXISTS "
                '(SELECT 1 FROM inventory_items WHERE order_id=orders.id AND id=?)'
            ).bind(order_id, item_id),
            self.db.prepare(
                'INSERT OR IGNORE INTO panel_clients(order_id,username) '
                'SELECT order_id,? FROM inventory_items WHERE id=?'
            ).bind(username, item_id),
        ])
        return results[0].meta.changes > 0

    async def mark_panel_waiting(self, order_id):
        await self.db.prepare(
            "UPDATE orders SET fulfillment_status='awaiting_inventory',"
            'inventory_waiting_at=COALESCE(inventory_waiting_at,CURRENT_TIMESTAMP) '
            "WHERE id=? AND status='approved' AND fulfillment_status='none'"
        ).bind(order_id).run()
