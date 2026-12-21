-- Activate only after deploying the Worker that accepts positive meta.changes.
-- Capture current state across the deployment window, without inventing decisions.
INSERT INTO order_events(order_id,event,status,fulfillment_status)
SELECT o.id,'migration_snapshot',o.status,o.fulfillment_status FROM orders o
WHERE NOT EXISTS (SELECT 1 FROM order_events e WHERE e.order_id=o.id)
OR o.status <> (SELECT status FROM order_events WHERE order_id=o.id ORDER BY id DESC LIMIT 1)
OR o.fulfillment_status <> (SELECT fulfillment_status FROM order_events WHERE order_id=o.id ORDER BY id DESC LIMIT 1);
CREATE TRIGGER orders_created_event AFTER INSERT ON orders BEGIN
  INSERT INTO order_events(order_id,event,status,fulfillment_status,actor_id)
  VALUES(NEW.id,'created',NEW.status,NEW.fulfillment_status,NEW.buyer_id);
END;
CREATE TRIGGER orders_changed_event AFTER UPDATE ON orders
WHEN OLD.status <> NEW.status OR OLD.fulfillment_status <> NEW.fulfillment_status
OR (OLD.cancelled_at IS NULL AND NEW.cancelled_at IS NOT NULL)
BEGIN
  INSERT INTO order_events(order_id,event,status,fulfillment_status,actor_id)
  VALUES(NEW.id,CASE WHEN NEW.cancelled_at IS NOT NULL THEN 'cancelled' ELSE 'state_changed' END,
    NEW.status,NEW.fulfillment_status,
    CASE WHEN NEW.cancelled_at IS NOT NULL THEN NEW.cancelled_by
    WHEN OLD.status = 'pending_review' THEN NEW.reviewed_by
    WHEN NEW.status IN ('delivery_started','delivered') THEN NEW.delivered_by
    WHEN NEW.status = 'pending_review' THEN NEW.buyer_id
    ELSE NULL END);
END;
