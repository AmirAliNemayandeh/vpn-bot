"""Safe paginated management projections and notification latches."""

ORDER_FILTERS = {
    'review': "status='pending_review'",
    'waiting': "status='approved' AND fulfillment_status='awaiting_inventory'",
    'issues': "status='delivery_started'",
}


class AdminStore:
    async def claim_admin_notification(self, event_key, admin_id):
        result = await self.db.prepare(
            "INSERT OR IGNORE INTO admin_notifications(event_key,admin_id,state) VALUES(?,?,'sending')"
        ).bind(event_key, admin_id).run()
        return result.meta.changes == 1

    async def finish_admin_notification(self, event_key, admin_id, success):
        await self.db.prepare(
            "UPDATE admin_notifications SET state=?,finished_at=CURRENT_TIMESTAMP "
            "WHERE event_key=? AND admin_id=? AND state='sending'"
        ).bind('sent' if success else 'needs_review', event_key, admin_id).run()

    async def admin_notification_state(self, event_key, admin_id):
        row = await self.db.prepare(
            'SELECT state FROM admin_notifications WHERE event_key=? AND admin_id=?'
        ).bind(event_key, admin_id).first()
        return row['state'] if row else None

    async def admin_notification_issues(self, admin_id):
        row = await self.db.prepare(
            "SELECT COUNT(*) AS n FROM admin_notifications WHERE admin_id=? AND state IN ('sending','needs_review')"
        ).bind(admin_id).first()
        return row['n']

    async def admin_orders(self, category, page):
        if category not in ORDER_FILTERS:
            return []
        result = await self.db.prepare(
            'SELECT id,buyer_id,plan_name,amount_toman,created_at,status,fulfillment_status,cancelled_at,display_name,public_code '
            'FROM orders WHERE '+ORDER_FILTERS[category]+
            ' ORDER BY created_at,id LIMIT 6 OFFSET ?'
        ).bind(page*5).run()
        return result.results

    async def order_history(self, order_id, page):
        result = await self.db.prepare(
            'SELECT event,status,fulfillment_status,actor_id,created_at FROM order_events '
            'WHERE order_id=? ORDER BY id DESC LIMIT 11 OFFSET ?'
        ).bind(order_id,page*10).run()
        return result.results

    async def admin_tickets(self, page):
        result = await self.db.prepare(
            "SELECT t.*, (SELECT COUNT(*) FROM support_messages m WHERE m.ticket_id=t.id "
            "AND m.delivery_state IN ('sending','needs_review')) AS issues "
            "FROM support_tickets t WHERE status='open' ORDER BY created_at,id LIMIT 6 OFFSET ?"
        ).bind(page*5).run()
        return result.results

    async def admin_counts(self):
        return await self.db.prepare(
            "SELECT (SELECT COUNT(*) FROM orders WHERE status='pending_review') AS review, "
            "(SELECT COUNT(*) FROM orders WHERE status='approved' AND fulfillment_status='awaiting_inventory') AS waiting, "
            "(SELECT COUNT(*) FROM orders WHERE status='delivery_started') AS issues, "
            "(SELECT COUNT(*) FROM support_tickets WHERE status='open') AS tickets, "
            "(SELECT COUNT(*) FROM support_messages WHERE delivery_state IN ('sending','needs_review')) AS support_issues"
        ).first()

    async def claim_stock_alert(self, plan_id, claim_id, threshold=2):
        count_sql = "(SELECT COUNT(*) FROM inventory_items WHERE plan_id=stock_alert_state.plan_id AND status='available')"
        results = await self.db.batch([
            self.db.prepare("INSERT OR IGNORE INTO stock_alert_state(plan_id,last_available,armed) VALUES(?,0,0)").bind(plan_id),
            self.db.prepare(f"UPDATE stock_alert_state SET armed=1 WHERE plan_id=? AND ({count_sql}>? "
                            f"OR (last_available=0 AND {count_sql}>0))").bind(plan_id,threshold),
            self.db.prepare(f"UPDATE stock_alert_state SET armed=0,claim_id=?,send_state='sending',notified_at=CURRENT_TIMESTAMP "
                            f"WHERE plan_id=? AND armed=1 AND {count_sql}<=? AND {count_sql}<last_available"
                            ).bind(claim_id,plan_id,threshold),
            self.db.prepare(f"UPDATE stock_alert_state SET last_available={count_sql} WHERE plan_id=?").bind(plan_id),
        ])
        return results[2].meta.changes==1

    async def finish_stock_alert(self, plan_id, claim_id, success):
        await self.db.prepare("UPDATE stock_alert_state SET send_state=? WHERE plan_id=? AND claim_id=? AND send_state='sending'"
                              ).bind('sent' if success else 'needs_review',plan_id,claim_id).run()

    async def stock_alert_issues(self):
        result = await self.db.prepare("SELECT plan_id,notified_at FROM stock_alert_state WHERE send_state IN ('sending','needs_review')").run()
        return result.results

    async def claim_support_input(self, source_key):
        result = await self.db.prepare('INSERT OR IGNORE INTO support_input_actions(source_key) VALUES(?)').bind(source_key).run()
        return result.meta.changes==1

    async def get_support_row(self, row_id):
        return await self.db.prepare('SELECT * FROM support_messages WHERE id=?').bind(row_id).first()

    async def reconcile_support(self, row_id, admin_id):
        result = await self.db.prepare(
            "UPDATE support_messages SET delivery_state='sent',reconciled_at=CURRENT_TIMESTAMP,reconciled_by=? "
            "WHERE id=? AND delivery_state IN ('sending','needs_review')"
        ).bind(admin_id,row_id).run()
        return result.meta.changes==1
