CREATE TABLE IF NOT EXISTS work_orders(
 customer int PRIMARY KEY REFERENCES customers, address text NOT NULL DEFAULT 'Central, demo address',
 phase text NOT NULL DEFAULT 'Assigned', note text DEFAULT '', attempts int DEFAULT 0,
 phone text, due timestamptz, channel text DEFAULT 'Simulation', sid text, next_turn int DEFAULT 0,
 hold boolean DEFAULT false);
ALTER TABLE tickets ADD COLUMN IF NOT EXISTS resolution text;
CREATE TABLE IF NOT EXISTS timeline(
 id bigint generated always as identity primary key, customer int, message text, stamp timestamptz default now());
CREATE TABLE IF NOT EXISTS suppressed(phone text primary key);
INSERT INTO work_orders(customer) SELECT id FROM customers ON CONFLICT DO NOTHING;
UPDATE technicians SET skills=CASE id WHEN 1 THEN ARRAY['washer','AC','fridge','TV']
 WHEN 2 THEN ARRAY['washer','microwave','AC','purifier'] ELSE ARRAY['washer','fridge','TV','microwave','purifier'] END,
 areas=ARRAY['Central','North','South'];

ALTER TABLE work_orders ADD COLUMN IF NOT EXISTS owner_key text;

-- Old studio databases marked only work_orders.phase on completion.
-- Keep history while enforcing uniqueness only for reservations still in use.
DO $$
BEGIN
    IF to_regclass('unique_active_visit_block') IS NULL THEN
        ALTER TABLE visits DROP CONSTRAINT IF EXISTS visits_status_check;
        ALTER TABLE visits ADD CONSTRAINT visits_status_check
            CHECK (status IN ('pending','confirmed','completed','cancelled'));
        CREATE UNIQUE INDEX unique_active_visit_block ON visits(tech,day,hour)
            WHERE status IN ('pending','confirmed');
        DROP INDEX IF EXISTS unique_block;
    END IF;
END $$;
CREATE OR REPLACE VIEW final_schedule AS
    SELECT * FROM visits WHERE status IN ('pending','confirmed');
UPDATE visits v SET status='completed' FROM work_orders w
WHERE v.customer=w.customer AND w.phase='Completed' AND v.status='confirmed';

-- Public replay protection and persisted call rate limits (isolated fixtures have their own table).
ALTER TABLE work_orders ADD COLUMN IF NOT EXISTS request_key text;
ALTER TABLE work_orders ADD COLUMN IF NOT EXISTS created_at timestamptz NOT NULL DEFAULT now();
CREATE UNIQUE INDEX IF NOT EXISTS work_orders_owner_request ON work_orders(owner_key,request_key) WHERE request_key IS NOT NULL;
CREATE INDEX IF NOT EXISTS work_orders_owner_created ON work_orders(owner_key,created_at);
CREATE TABLE IF NOT EXISTS call_attempts(phone_hash text NOT NULL,attempted timestamptz NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS call_attempts_time ON call_attempts(attempted);
