"""D1 persistence for orders. Conditional writes make webhook retries harmless."""
import discounts
from support_store import SupportStore
from admin_store import AdminStore
from order_input_store import OrderInputStore
from wallet_store import WalletStore
from renewal_store import RenewalStore
from extras_store import ExtrasStore
from accounting_store import AccountingStore
from uuid import uuid4


def changed(result) -> bool:
    # D1 reports sqlite3_total_changes(): audit triggers also count. All callers
    # conditionally target at most one business row, so a positive count wins.
    return result.meta.changes > 0


class Store(SupportStore, AdminStore, OrderInputStore, WalletStore, RenewalStore, AccountingStore, ExtrasStore):
    # True when the panel creates links on demand, so sales do not need stock.
    auto_provision = False

    def __init__(self, db):
        self.db = db

    async def insert_user(self, user_id: int) -> None:
        await self.db.prepare(
            "INSERT OR IGNORE INTO users (telegram_user_id) VALUES (?)"
        ).bind(user_id).run()

    async def list_plans(self, category=None):
        result = await self.db.prepare(
            "SELECT id, name, price_toman, duration_days, volume_gb, category, "
            "(SELECT COUNT(*) FROM inventory_items WHERE plan_id = plans.id AND status = 'available') AS available_count "
            "FROM plans WHERE active = 1 AND category != 'custom' "
            "AND (? IS NULL OR category = ?) ORDER BY volume_gb, id"
        ).bind(category, category).run()
        return [self._sellable(row) for row in result.results]

    def _sellable(self, plan):
        if plan and self.auto_provision:
            plan = dict(plan, available_count=max(plan['available_count'], 1))
        return plan

    async def get_plan(self, plan_id: int):
        return self._sellable(await self.db.prepare(
            "SELECT id, name, price_toman, duration_days, volume_gb, category, "
            "(SELECT COUNT(*) FROM inventory_items WHERE plan_id = plans.id AND status = 'available') AS available_count "
            "FROM plans WHERE id = ? AND active = 1 LIMIT 1"
        ).bind(plan_id).first())

    async def get_order(self, order_id: str):
        return await self.db.prepare("SELECT * FROM orders WHERE id = ? LIMIT 1").bind(order_id).first()

    async def delivered_item(self, order_id: str, buyer_id: int):
        return await self.db.prepare(
            "SELECT i.id,i.plan_id,i.fingerprint,i.nonce_b64,i.ciphertext_b64 "
            "FROM inventory_items i JOIN orders o ON o.id=i.order_id "
            "WHERE o.id=? AND o.buyer_id=? AND o.status='delivered' "
            "AND i.status='delivered' AND o.delivery_source='inventory' LIMIT 1"
        ).bind(order_id,buyer_id).first()

    async def latest_order(self, user_id: int):
        return await self.db.prepare(
            "SELECT * FROM orders WHERE buyer_id = ? ORDER BY created_at DESC, rowid DESC LIMIT 1"
        ).bind(user_id).first()

    async def buyer_orders(self, user_id: int, page: int = 0):
        result = await self.db.prepare(
            "SELECT id,buyer_id,plan_name,amount_toman,created_at,status,fulfillment_status,cancelled_at,display_name,public_code "
            "FROM orders WHERE buyer_id = ? ORDER BY created_at DESC,rowid DESC LIMIT 6 OFFSET ?"
        ).bind(user_id, page * 5).run()
        return result.results

    async def prompt_cancel(self, order_id: str, buyer_id: int) -> bool:
        result = await self.db.prepare(
            "UPDATE orders SET cancel_prompted_at = CURRENT_TIMESTAMP WHERE id = ? AND buyer_id = ? "
            "AND status = 'awaiting_receipt' AND receipt_file_id IS NULL AND cancelled_at IS NULL"
        ).bind(order_id, buyer_id).run()
        return changed(result)

    async def cancel_order(self, order_id: str, buyer_id: int) -> bool:
        result = await self.db.prepare(
            "UPDATE orders SET cancelled_at = CURRENT_TIMESTAMP,cancelled_by = ? "
            "WHERE id = ? AND buyer_id = ? AND status = 'awaiting_receipt' "
            "AND receipt_file_id IS NULL AND cancelled_at IS NULL AND cancel_prompted_at IS NOT NULL"
        ).bind(buyer_id, order_id, buyer_id).run()
        return changed(result)

    async def active_order(self, user_id: int):
        return await self.db.prepare(
            "SELECT * FROM orders WHERE buyer_id = ? AND cancelled_at IS NULL AND status IN ('awaiting_receipt', 'pending_review', 'approved', 'delivery_started') LIMIT 1"
        ).bind(user_id).first()

    async def create_order(self, order_id: str, user_id: int, plan_id: int, callback_id: str,
                           display_name=None, name_key=None, public_code=None, payment_method='card'):
        if payment_method not in ('card', 'wallet'):
            raise ValueError('Invalid payment method')
        plan = await self.db.prepare('SELECT price_toman FROM plans WHERE id=?').bind(plan_id).first()
        if plan:
            await discounts.reserve(self, order_id, user_id, plan['price_toman'], payment_method == 'wallet')
        result = await self.db.prepare(
            "INSERT OR IGNORE INTO orders "
            "(id, buyer_id, plan_id, plan_name, amount_toman, duration_days, volume_gb, source_callback_id,display_name,display_name_key,public_code,payment_method,status,unlimited) "
            "SELECT ?, ?, id, name, " + discounts.priced('price_toman') + ", duration_days, volume_gb, ?,?,?,?,?,CASE WHEN ?='wallet' THEN 'approved' ELSE 'awaiting_receipt' END, category='unlimited' "
            "FROM plans WHERE id = ? AND active = 1 AND ("
            "(category != 'custom' AND (?=1 OR EXISTS (SELECT 1 FROM inventory_items "
            "WHERE plan_id = plans.id AND status = 'available'))) "
            "OR (category = 'custom' AND EXISTS (SELECT 1 FROM purchase_drafts "
            "WHERE id=? AND plan_id=plans.id AND buyer_id=? AND source_callback_id=? AND custom_token IS NOT NULL)))"
        ).bind(order_id, user_id, order_id, callback_id,display_name,name_key,public_code or 'S'+uuid4().hex[:8].upper(),
               payment_method,payment_method,plan_id,int(self.auto_provision),order_id,user_id,callback_id).run()
        # A retry finds only this source's order; another order never substitutes it.
        order = await self.db.prepare(
            "SELECT * FROM orders WHERE source_callback_id = ? AND buyer_id = ? LIMIT 1"
        ).bind(callback_id, user_id).first()
        if order:
            await discounts.consume(self, order['id'], user_id)
        return order, changed(result)

    async def attach_receipt(self, user_id: int, message_id: int, file_id: str, order_id=None):
        existing=await self.receipt_order(user_id,message_id)
        if existing:
            return existing,False
        if order_id is None:
            waiting=await self.awaiting_receipts(user_id)
            if len(waiting)!=1:
                return None,False
            order_id=waiting[0]['id']
        await self.save_receipt_upload(user_id,message_id,file_id)
        await self.db.prepare(
            "UPDATE receipt_uploads SET selected_order_id=? WHERE buyer_id=? AND message_id=? AND file_id=? "
            "AND selected_order_id IS NULL AND EXISTS(SELECT 1 FROM orders WHERE id=? AND buyer_id=? "
            "AND cancelled_at IS NULL AND (status='awaiting_receipt' OR (status='pending_review' "
            "AND EXISTS(SELECT 1 FROM receipt_inputs WHERE user_id=? AND order_id=orders.id))))"
        ).bind(order_id,user_id,message_id,file_id,order_id,user_id,user_id).run()
        result = await self.db.prepare(
            "UPDATE OR IGNORE orders SET receipt_file_id = ?, receipt_message_id = ?, "
            "receipt_at = CURRENT_TIMESTAMP, status = 'pending_review', "
            "approval_prompted_at=NULL, admin_notified_at=NULL "
            "WHERE buyer_id = ? AND id=? AND cancelled_at IS NULL "
            "AND (status='awaiting_receipt' OR (status='pending_review' "
            "AND EXISTS(SELECT 1 FROM receipt_inputs WHERE user_id=? AND order_id=orders.id))) "
            "AND ? > COALESCE(receipt_message_id,0) "
            "AND NOT EXISTS(SELECT 1 FROM payment_receipt_history WHERE buyer_id=? AND message_id=?)"
            " AND EXISTS(SELECT 1 FROM receipt_uploads WHERE buyer_id=? AND message_id=? AND file_id=? AND selected_order_id=orders.id)"
        ).bind(file_id,message_id,user_id,order_id,user_id,message_id,user_id,message_id,user_id,message_id,file_id).run()
        order = await self.db.prepare(
            "SELECT * FROM orders WHERE buyer_id = ? AND receipt_message_id = ? LIMIT 1"
        ).bind(user_id, message_id).first()
        return order, changed(result)

    async def mark_admin_notified(self, order_id: str, receipt_message_id: int) -> None:
        await self.db.prepare(
            "UPDATE orders SET admin_notified_at = CURRENT_TIMESTAMP "
            "WHERE id = ? AND receipt_message_id=? AND status = 'pending_review' AND admin_notified_at IS NULL"
        ).bind(order_id,receipt_message_id).run()

    async def review_order(self, order_id: str, admin_id: int, decision: str):
        if decision not in ("approved", "rejected"):
            raise ValueError("Invalid review decision")
        approval_guard = " AND approval_prompted_at IS NOT NULL" if decision == "approved" else ""
        result = await self.db.prepare(
            "UPDATE orders SET status = ?, reviewed_at = CURRENT_TIMESTAMP, reviewed_by = ? "
            "WHERE id = ? AND status = 'pending_review' AND receipt_file_id IS NOT NULL" + approval_guard
        ).bind(decision, admin_id, order_id).run()
        return await self.get_order(order_id), changed(result)

    async def prompt_approval(self, order_id: str) -> None:
        await self.db.prepare(
            "UPDATE orders SET approval_prompted_at = CURRENT_TIMESTAMP "
            "WHERE id = ? AND status = 'pending_review' AND approval_prompted_at IS NULL"
        ).bind(order_id).run()

    async def claim_delivery(self, order_id: str, admin_id: int, message_id: int):
        result = await self.db.prepare(
            "UPDATE orders SET status = 'delivery_started', delivered_by = ?, "
            "delivery_command_message_id = ?, delivery_started_at = CURRENT_TIMESTAMP, "
            "delivery_source = 'manual', fulfillment_status = 'manual' "
            "WHERE id = ? AND status = 'approved' AND (reviewed_by IS NOT NULL OR payment_method='wallet') "
            "AND fulfillment_status IN ('none', 'awaiting_inventory', 'legacy_manual') "
            "AND NOT EXISTS (SELECT 1 FROM inventory_items WHERE order_id = orders.id)"
        ).bind(admin_id, message_id, order_id).run()
        return await self.get_order(order_id), changed(result)

    async def mark_delivered(self, order_id: str, admin_id: int, message_id: int) -> bool:
        result = await self.db.prepare(
            "UPDATE orders SET status = 'delivered', delivered_at = CURRENT_TIMESTAMP "
            "WHERE id = ? AND status = 'delivery_started' AND delivered_by = ? "
            "AND delivery_command_message_id = ? AND delivery_source = 'manual'"
        ).bind(order_id, admin_id, message_id).run()
        return changed(result)

    async def stock_counts(self):
        result = await self.db.prepare(
            "SELECT p.id, p.name, p.volume_gb, "
            "SUM(CASE WHEN i.status = 'available' THEN 1 ELSE 0 END) AS available, "
            "SUM(CASE WHEN i.status = 'assigned' THEN 1 ELSE 0 END) AS assigned, "
            "SUM(CASE WHEN i.status = 'delivered' THEN 1 ELSE 0 END) AS delivered "
            "FROM plans p LEFT JOIN inventory_items i ON i.plan_id = p.id "
            "WHERE p.active = 1 AND p.category != 'custom' GROUP BY p.id ORDER BY p.volume_gb,p.id"
        ).run()
        return result.results

    async def set_stock_input(self, admin_id: int, plan_id: int) -> bool:
        if await self.get_plan(plan_id) is None:
            return False
        await self.db.prepare(
            "INSERT INTO admin_stock_input (admin_id, plan_id,session_id) VALUES (?, ?,?) "
            "ON CONFLICT(admin_id) DO UPDATE SET plan_id = excluded.plan_id, session_id=excluded.session_id,started_at = CURRENT_TIMESTAMP"
        ).bind(admin_id, plan_id,uuid4().hex).run()
        return True

    async def get_stock_input(self, admin_id: int):
        return await self.db.prepare(
            "SELECT plan_id,session_id FROM admin_stock_input WHERE admin_id = ?"
        ).bind(admin_id).first()

    async def clear_stock_input(self, admin_id: int) -> None:
        await self.db.prepare("DELETE FROM admin_stock_input WHERE admin_id = ?").bind(admin_id).run()

    async def add_stock(self, plan_id: int, admin_id: int, sealed_items: list[tuple]):
        if await self.get_plan(plan_id) is None:
            raise ValueError("Unknown plan")
        if not sealed_items:
            return 0, 0
        statements = [self.db.prepare(
            "INSERT OR IGNORE INTO inventory_items "
            "(id, plan_id, fingerprint, nonce_b64, ciphertext_b64, created_by) "
            "VALUES (?, ?, ?, ?, ?, ?)"
        ).bind(item_id, plan_id, sealed.fingerprint, sealed.nonce_b64,
               sealed.ciphertext_b64, admin_id) for item_id, sealed in sealed_items]
        results = await self.db.batch(statements)
        inserted = sum(changed(result) for result in results)
        return inserted, len(sealed_items) - inserted

    async def list_available_stock(self, plan_id: int, offset: int = 0):
        result = await self.db.prepare(
            "SELECT id, created_at FROM inventory_items "
            "WHERE plan_id = ? AND status = 'available' "
            "ORDER BY created_at, id LIMIT 11 OFFSET ?"
        ).bind(plan_id, offset).run()
        return result.results

    async def disable_stock(self, item_id: str, plan_id: int, admin_id: int) -> bool:
        result = await self.db.prepare(
            "UPDATE inventory_items SET status = 'disabled', disabled_at = CURRENT_TIMESTAMP, disabled_by = ? "
            "WHERE id = ? AND plan_id = ? AND status = 'available'"
        ).bind(admin_id, item_id, plan_id).run()
        return changed(result)

    async def disable_stock_by_fingerprint(self, fingerprint: str, admin_id: int) -> bool:
        result = await self.db.prepare(
            "UPDATE inventory_items SET status = 'disabled', disabled_at = CURRENT_TIMESTAMP, disabled_by = ? "
            "WHERE fingerprint = ? AND status = 'available'"
        ).bind(admin_id, fingerprint).run()
        return changed(result)

    async def waiting_orders(self, plan_id: int, limit: int = 50):
        result = await self.db.prepare(
            "SELECT id FROM orders WHERE plan_id = ? AND status = 'approved' "
            "AND fulfillment_status = 'awaiting_inventory' "
            "ORDER BY reviewed_at, created_at, id LIMIT ?"
        ).bind(plan_id, limit).run()
        return result.results

    async def inventory_issues(self):
        result = await self.db.prepare(
            "SELECT id, buyer_id, plan_id, display_name, public_code FROM orders WHERE fulfillment_status = 'needs_review' "
            "ORDER BY delivery_issue_at DESC LIMIT 20"
        ).run()
        return result.results

    async def reserve_inventory(self, order_id: str):
        results = await self.db.batch([
            self.db.prepare(
                "UPDATE orders SET status = 'delivery_started', fulfillment_status = 'reserved', "
                "delivery_source = 'inventory', delivery_started_at = CURRENT_TIMESTAMP, delivered_by = reviewed_by "
                "WHERE id = ? AND status = 'approved' AND (reviewed_by IS NOT NULL OR payment_method='wallet') "
                "AND fulfillment_status IN ('none', 'awaiting_inventory') "
                "AND EXISTS (SELECT 1 FROM inventory_items WHERE plan_id = orders.plan_id AND status = 'available') "
                "AND NOT EXISTS (SELECT 1 FROM inventory_items WHERE order_id = orders.id)"
            ).bind(order_id),
            self.db.prepare(
                "UPDATE inventory_items SET status = 'assigned', order_id = ?, assigned_at = CURRENT_TIMESTAMP "
                "WHERE id = (SELECT id FROM inventory_items WHERE plan_id = "
                "(SELECT plan_id FROM orders WHERE id = ?) AND status = 'available' "
                "ORDER BY created_at, id LIMIT 1) "
                "AND NOT EXISTS (SELECT 1 FROM inventory_items WHERE order_id = ?) "
                "AND EXISTS (SELECT 1 FROM orders WHERE id = ? AND status = 'delivery_started' "
                "AND fulfillment_status = 'reserved' AND delivery_source = 'inventory')"
            ).bind(order_id, order_id, order_id, order_id),
        ])
        if changed(results[0]) != changed(results[1]):
            raise RuntimeError("Inventory reservation invariant failed")
        if not changed(results[0]):
            waiting = await self.db.prepare(
                "UPDATE orders SET fulfillment_status = 'awaiting_inventory', "
                "inventory_waiting_at = COALESCE(inventory_waiting_at, CURRENT_TIMESTAMP) "
                "WHERE id = ? AND status = 'approved' "
                "AND fulfillment_status = 'none' "
                "AND NOT EXISTS (SELECT 1 FROM inventory_items WHERE plan_id = orders.plan_id AND status = 'available')"
            ).bind(order_id).run()
            return None, changed(waiting)
        row = await self.db.prepare(
            "SELECT id, plan_id, fingerprint, nonce_b64, ciphertext_b64, order_id "
            "FROM inventory_items WHERE order_id = ? AND status = 'assigned' LIMIT 1"
        ).bind(order_id).first()
        if row is None:
            raise RuntimeError("Reserved inventory row missing")
        return row, False

    async def mark_inventory_delivered(self, order_id: str) -> bool:
        results = await self.db.batch([
            self.db.prepare(
                "UPDATE orders SET status = 'delivered', fulfillment_status = 'delivered', "
                "delivered_at = CURRENT_TIMESTAMP WHERE id = ? AND status = 'delivery_started' "
                "AND fulfillment_status = 'reserved' AND delivery_source = 'inventory' "
                "AND EXISTS (SELECT 1 FROM inventory_items WHERE order_id = orders.id AND status = 'assigned')"
            ).bind(order_id),
            self.db.prepare(
                "UPDATE inventory_items SET status = 'delivered', delivered_at = CURRENT_TIMESTAMP "
                "WHERE order_id = ? AND status = 'assigned' "
                "AND EXISTS (SELECT 1 FROM orders WHERE id = ? AND status = 'delivered' "
                "AND fulfillment_status = 'delivered' AND delivery_source = 'inventory')"
            ).bind(order_id, order_id),
        ])
        if changed(results[0]) != changed(results[1]):
            raise RuntimeError("Inventory delivery invariant failed")
        return changed(results[0])

    async def mark_inventory_issue(self, order_id: str) -> None:
        await self.db.prepare(
            "UPDATE orders SET fulfillment_status = 'needs_review', delivery_issue_at = CURRENT_TIMESTAMP "
            "WHERE id = ? AND status = 'delivery_started' AND delivery_source = 'inventory' "
            "AND fulfillment_status = 'reserved'"
        ).bind(order_id).run()

    async def mark_inventory_wait_notified(self, order_id: str, recipient: str) -> bool:
        if recipient not in ("admin", "buyer"):
            raise ValueError("Invalid inventory notification recipient")
        column = "inventory_admin_notified_at" if recipient == "admin" else "inventory_buyer_notified_at"
        result = await self.db.prepare(
            f"UPDATE orders SET {column} = CURRENT_TIMESTAMP "
            f"WHERE id = ? AND fulfillment_status = 'awaiting_inventory' AND {column} IS NULL"
        ).bind(order_id).run()
        return changed(result)
