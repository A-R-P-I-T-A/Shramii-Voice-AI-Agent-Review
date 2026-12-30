-- Synthetic channel script. Each seeded standby customer has an explicit reply.
CREATE TABLE IF NOT EXISTS standby_script(
 customer int PRIMARY KEY REFERENCES customers, reply text NOT NULL CHECK(reply IN ('1','2')));
INSERT INTO standby_script SELECT customer,'1' FROM waitlist ON CONFLICT DO NOTHING;
CREATE TABLE IF NOT EXISTS standby_events(
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 customer int REFERENCES customers, tech int REFERENCES technicians, day date, hour int,
 event text CHECK(event IN ('offer','accepted','declined')), message text NOT NULL,
 recorded timestamptz DEFAULT clock_timestamp());
