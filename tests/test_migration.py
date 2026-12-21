import sqlite3
from pathlib import Path
import pytest


ROOT = Path(__file__).resolve().parents[1]


def test_order_input_upgrade_is_phased_preserves_existing_rows_and_short_code():
    db=sqlite3.connect(':memory:',isolation_level=None)
    db.row_factory=sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    paths=sorted((ROOT/'migrations').glob('*.sql'))
    for path in paths[:11]:
        db.executescript(path.read_text(encoding='utf-8'))
    insert="INSERT INTO orders(id,buyer_id,plan_id,plan_name,amount_toman,duration_days,volume_gb,source_callback_id) VALUES(?,42,25,'snapshot',175000,30,25,?)"
    db.execute(insert,('A'*32,'old'))
    db.execute('INSERT INTO admin_stock_input(admin_id,plan_id) VALUES(999,25)')
    before=dict(db.execute('SELECT * FROM orders').fetchone())
    db.executescript(paths[11].read_text(encoding='utf-8'))
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(insert,('B'*32,'new'))
    order=dict(db.execute('SELECT * FROM orders').fetchone())
    assert all(order[key]==value for key,value in before.items())
    assert order['public_code']=='S000001' and order['display_name'] is None
    assert len(db.execute('SELECT session_id FROM admin_stock_input').fetchone()[0])==32
    db.executescript(paths[12].read_text(encoding='utf-8'))
    db.execute(insert,('B'*32,'new'))
    assert db.execute('SELECT COUNT(*) FROM orders').fetchone()[0]==2
    assert db.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='trigger' AND name='receipt_target_guard'").fetchone()[0]==1
    assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
    assert db.execute('PRAGMA foreign_key_check').fetchall()==[]


def test_inventory_migration_preserves_existing_users_and_approved_order():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    for name in ("0001_users.sql", "0002_plans.sql", "0003_orders.sql", "0004_approval_prompt.sql"):
        db.executescript((ROOT / "migrations" / name).read_text(encoding="utf-8"))
    db.execute("INSERT INTO users (telegram_user_id) VALUES (42)")
    db.execute(
        "INSERT INTO orders (id, buyer_id, plan_id, plan_name, amount_toman, duration_days, "
        "volume_gb, source_callback_id, status, reviewed_by) "
        "VALUES (?, 42, 25, 'پلن ۲۵ گیگ', 175000, 30, 25, 'old-callback', 'approved', 999)",
        ("A" * 32,),
    )
    db.executescript((ROOT / "migrations" / "0005_inventory.sql").read_text(encoding="utf-8"))
    assert db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1
    row = db.execute("SELECT * FROM orders WHERE id = ?", ("A" * 32,)).fetchone()
    assert row["status"] == "approved" and row["fulfillment_status"] == "legacy_manual"
    assert row["reviewed_by"] == 999 and row["amount_toman"] == 175000


def test_all_new_migrations_preserve_order_user_inventory_and_constraints():
    db = sqlite3.connect(':memory:', isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    for path in sorted((ROOT / 'migrations').glob('*.sql'))[:5]:
        db.executescript(path.read_text(encoding='utf-8'))
    db.execute('INSERT INTO users(telegram_user_id) VALUES(42)')
    db.execute("INSERT INTO orders(id,buyer_id,plan_id,plan_name,amount_toman,duration_days,volume_gb,source_callback_id) "
               "VALUES(?,42,50,'snapshot',320000,30,50,'old')", ('A'*32,))
    db.execute("INSERT INTO inventory_items(id,plan_id,fingerprint,nonce_b64,ciphertext_b64,created_by) "
               "VALUES(?,50,'fake-fingerprint','fake-nonce','fake-ciphertext',999)", ('a'*32,))
    before_order = dict(db.execute('SELECT * FROM orders').fetchone())
    before_stock = dict(db.execute('SELECT * FROM inventory_items').fetchone())
    for path in sorted((ROOT / 'migrations').glob('*.sql'))[5:]:
        db.executescript(path.read_text(encoding='utf-8'))
    order = dict(db.execute('SELECT * FROM orders').fetchone())
    assert all(order[key]==value for key,value in before_order.items())
    assert dict(db.execute('SELECT * FROM inventory_items').fetchone())==before_stock
    assert db.execute('SELECT price_toman FROM plans WHERE id=50').fetchone()[0]==300000
    assert db.execute('SELECT COUNT(*) FROM users').fetchone()[0]==1
    assert db.execute('PRAGMA foreign_key_check').fetchall()==[]
    assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
    event=db.execute('SELECT * FROM order_events').fetchone()
    assert event['event']=='migration_snapshot' and event['actor_id'] is None
    # Cancellation retains the row, removes only the open-order uniqueness lock.
    db.execute("UPDATE orders SET cancelled_at=CURRENT_TIMESTAMP,cancelled_by=42 WHERE id=?", ('A'*32,))
    db.execute("INSERT INTO orders(id,buyer_id,plan_id,plan_name,amount_toman,duration_days,volume_gb,source_callback_id) "
               "VALUES(?,42,25,'new',175000,30,25,'new')", ('B'*32,))
    assert db.execute('SELECT COUNT(*) FROM orders').fetchone()[0]==2
    assert db.execute("SELECT COUNT(*) FROM order_events WHERE event='cancelled'").fetchone()[0]==1


def test_audit_activation_preserves_old_write_results_until_new_worker_deployed():
    db = sqlite3.connect(':memory:', isolation_level=None)
    db.row_factory=sqlite3.Row
    for path in sorted((ROOT/'migrations').glob('*.sql'))[:8]:
        db.executescript(path.read_text(encoding='utf-8'))
    before=db.total_changes
    db.execute("INSERT INTO orders(id,buyer_id,plan_id,plan_name,amount_toman,duration_days,volume_gb,source_callback_id) "
               "VALUES(?,42,25,'fake',175000,30,25,'before-deploy')",('A'*32,))
    assert db.total_changes-before==1
    db.executescript((ROOT/'migrations'/'0009_order_audit.sql').read_text(encoding='utf-8'))
    assert db.execute('SELECT event FROM order_events').fetchone()[0]=='migration_snapshot'
    before=db.total_changes
    db.execute("UPDATE orders SET status='pending_review' WHERE id=?",('A'*32,))
    assert db.total_changes-before==2  # business row plus safe audit event
    event=db.execute('SELECT * FROM order_events ORDER BY id DESC LIMIT 1').fetchone()
    assert event['actor_id']==42 and event['status']=='pending_review'
