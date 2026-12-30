-- Each mock fixture retains one service day through app restarts.
CREATE TABLE demo_calendar(service_date date PRIMARY KEY);
INSERT INTO demo_calendar VALUES(COALESCE(NULLIF(current_setting('repair.today',true),'')::date,current_date)+1);
CREATE FUNCTION service_day() RETURNS date LANGUAGE sql STABLE AS
'SELECT service_date FROM demo_calendar';
CREATE TABLE customers(id int PRIMARY KEY, name text NOT NULL, appliance text NOT NULL, area text NOT NULL, opted_out boolean DEFAULT false);
CREATE TABLE technicians(id int PRIMARY KEY, name text NOT NULL, skills text[], areas text[], available boolean DEFAULT true);
CREATE TABLE visits(
 customer int PRIMARY KEY REFERENCES customers, tech int REFERENCES technicians,
 day date NOT NULL, hour int NOT NULL CHECK(hour IN (9,11,13,15,17)),
 status text NOT NULL CHECK(status IN ('pending','confirmed','cancelled')),
 details jsonb DEFAULT '{}'
);
-- Each block covers 90 minutes of service plus 30 minutes of travel.
CREATE UNIQUE INDEX unique_block ON visits(tech,day,hour) WHERE status <> 'cancelled';
CREATE VIEW final_schedule AS SELECT * FROM visits WHERE status <> 'cancelled';
CREATE TABLE waitlist(customer int PRIMARY KEY REFERENCES customers, preferred int[], requested timestamptz, status text DEFAULT 'waiting');
CREATE TABLE call_responses(id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, customer int REFERENCES customers, reply text, recorded timestamptz DEFAULT now());
CREATE TABLE tickets(id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, customer int REFERENCES customers, priority text, reason text, created timestamptz DEFAULT now());
INSERT INTO customers SELECT i,'Demo '||i,'washer','Central' FROM generate_series(1,14) i;
INSERT INTO technicians SELECT i, (ARRAY['Anu','Dev','Ria'])[i], ARRAY['washer'],ARRAY['Central'] FROM generate_series(1,3) i;
INSERT INTO visits SELECT i,1+(i-1)%3,service_day(),9+2*((i-1)/3),'pending' FROM generate_series(1,10) i;
INSERT INTO waitlist SELECT i,ARRAY[9,11,13,15,17],now()+i*interval '1 minute' FROM generate_series(11,14) i;
