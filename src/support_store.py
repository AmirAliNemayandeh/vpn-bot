"""Durable support routing and outbound send claims."""


class SupportStore:
    async def get_interaction(self, user_id):
        return await self.db.prepare('SELECT * FROM interaction_state WHERE user_id = ?').bind(user_id).first()

    async def set_interaction(self, user_id, kind, target_id, order_id=None):
        await self.db.prepare(
            'INSERT INTO interaction_state(user_id,kind,target_id,order_id) VALUES(?,?,?,?) '
            'ON CONFLICT(user_id) DO UPDATE SET kind=excluded.kind,target_id=excluded.target_id,'
            'order_id=excluded.order_id,started_at=CURRENT_TIMESTAMP'
        ).bind(user_id, kind, target_id, order_id).run()

    async def clear_interaction(self, user_id):
        await self.db.prepare('DELETE FROM interaction_state WHERE user_id = ?').bind(user_id).run()

    async def get_ticket(self, ticket_id):
        return await self.db.prepare('SELECT * FROM support_tickets WHERE id = ?').bind(ticket_id).first()

    async def support_source(self, user_id, message_id):
        return await self.db.prepare('SELECT * FROM support_messages WHERE sender_id = ? AND source_message_id = ?'
                                     ).bind(user_id, message_id).first()

    async def record_support(self, user_id, message_id, state, body, photo, row_id):
        # State is consumed in the same transaction as the new message. Concurrent
        # messages cannot silently become messages for another conversation.
        target, kind = state['target_id'], state['kind']
        direction = 'admin' if kind == 'admin_reply' else 'buyer'
        statements = []
        if kind == 'support_new':
            statements.append(self.db.prepare(
                "INSERT OR IGNORE INTO support_tickets(id,buyer_id,order_id) SELECT target_id,user_id,order_id "
                "FROM interaction_state WHERE user_id = ? AND kind = ? AND target_id = ? "
                "AND (order_id IS NULL OR EXISTS(SELECT 1 FROM orders WHERE id=order_id AND buyer_id=?))"
            ).bind(user_id, kind, target, user_id))
        statements.append(self.db.prepare(
            "INSERT OR IGNORE INTO support_messages(id,ticket_id,sender_id,source_message_id,direction,body,photo_file_id) "
            "SELECT ?,t.id,?,?,?, ?,? FROM support_tickets t JOIN interaction_state s ON s.target_id=t.id "
            "WHERE s.user_id=? AND s.kind=? AND s.target_id=? AND t.status='open' "
            "AND (?='admin' OR t.buyer_id=?) "
            "AND NOT EXISTS(SELECT 1 FROM support_messages WHERE ticket_id=t.id AND direction='admin' "
            "AND delivery_state IN ('sending','needs_review') AND ?='admin')"
        ).bind(row_id, user_id, message_id, direction, body, photo, user_id, kind, target, direction, user_id, direction))
        statements.append(self.db.prepare(
            'DELETE FROM interaction_state WHERE user_id=? AND kind=? AND target_id=? '
            'AND EXISTS(SELECT 1 FROM support_messages WHERE sender_id=? AND source_message_id=?)'
        ).bind(user_id, kind, target, user_id, message_id))
        await self.db.batch(statements)
        return await self.support_source(user_id, message_id)

    async def claim_support_send(self, row_id, ack=False):
        column = 'ack_state' if ack else 'delivery_state'
        result = await self.db.prepare(
            f"UPDATE support_messages SET {column}='sending' WHERE id=? AND {column}='queued'"
        ).bind(row_id).run()
        return result.meta.changes == 1

    async def finish_support_send(self, row_id, success, ack=False):
        column = 'ack_state' if ack else 'delivery_state'
        await self.db.prepare(
            f"UPDATE support_messages SET {column}=?,sent_at=CASE WHEN ?=1 THEN CURRENT_TIMESTAMP ELSE sent_at END "
            f"WHERE id=? AND {column}='sending'"
        ).bind('sent' if success else 'needs_review', int(success and not ack), row_id).run()

    async def buyer_tickets(self, user_id, page):
        result = await self.db.prepare(
            'SELECT * FROM support_tickets WHERE buyer_id=? ORDER BY created_at DESC,rowid DESC LIMIT 6 OFFSET ?'
        ).bind(user_id, page*5).run()
        return result.results

    async def ticket_messages(self, ticket_id, page):
        result = await self.db.prepare(
            'SELECT id,sender_id,direction,body,photo_file_id,delivery_state,created_at FROM support_messages '
            'WHERE ticket_id=? ORDER BY created_at DESC,rowid DESC LIMIT 6 OFFSET ?'
        ).bind(ticket_id, page*5).run()
        return result.results

    async def close_ticket(self, ticket_id, admin_id):
        result = await self.db.prepare(
            "UPDATE support_tickets SET status='closed',closed_at=CURRENT_TIMESTAMP,closed_by=? WHERE id=? "
            "AND status='open' AND NOT EXISTS(SELECT 1 FROM support_messages WHERE ticket_id=? "
            "AND delivery_state IN ('sending','needs_review','queued'))"
        ).bind(admin_id, ticket_id, ticket_id).run()
        return result.meta.changes == 1
