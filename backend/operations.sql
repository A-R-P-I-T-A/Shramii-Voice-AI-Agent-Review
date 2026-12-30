-- A single two-day simulation. Minute zero is midnight today in India.
CREATE TABLE clock(minute int NOT NULL CHECK(minute BETWEEN 0 AND 2880));
INSERT INTO clock VALUES(480);
ALTER TABLE customers ADD phone text;
UPDATE customers SET phone='00000000'||lpad(id::text,2,'0');
INSERT INTO customers VALUES(15,'Demo 15','fridge','North',false,'0000000015');
CREATE INDEX lookup_phone ON customers(phone);
CREATE INDEX lookup_name ON customers(lower(name));
CREATE TABLE products(customer int REFERENCES customers,model text,PRIMARY KEY(customer,model));
UPDATE customers SET appliance='fridge',area='North' WHERE id IN (3,6,9,12);
INSERT INTO products SELECT id,appliance||'-A' FROM customers;
UPDATE technicians SET skills=ARRAY['washer','fridge'],areas=ARRAY['Central','North'] WHERE id=2;
UPDATE technicians SET skills=ARRAY['fridge'],areas=ARRAY['North'] WHERE id=3;
ALTER TABLE technicians ADD starts int DEFAULT 9, ADD ends int DEFAULT 19;
ALTER TABLE visits DROP CONSTRAINT visits_status_check;
ALTER TABLE visits ADD CHECK(status IN ('pending','confirmed','cancelled','held','unresolved'));
ALTER TABLE waitlist ADD problem text DEFAULT 'Service request', ADD duration int DEFAULT 90;
CREATE TABLE offers(id serial PRIMARY KEY,customer int REFERENCES customers,tech int REFERENCES technicians,
 hour int,expires int,status text DEFAULT 'open');
CREATE UNIQUE INDEX one_offer ON offers(tech,hour) WHERE status='open';
ALTER TABLE tickets ADD owner text, ADD resolution text, ADD contact text, ADD opened int;
CREATE TABLE suppression(phone text PRIMARY KEY);
CREATE TABLE events(id serial PRIMARY KEY,minute int, actor text, customer int, action text,reason text);
CREATE TABLE staff(name text PRIMARY KEY,role text);
INSERT INTO staff VALUES ('manager','admin'),('Anu','tech'),('Dev','tech'),('Ria','tech'),
 ('Mira','support'),('Ravi','support'),('Asha','emergency'),('Joy','emergency');
CREATE TABLE notifications(id serial PRIMARY KEY,customer int,kind text,minute int,attempts int,status text,
 UNIQUE(customer,kind));
CREATE TABLE delivery_attempts(notification int REFERENCES notifications,attempt int,
    status text,minute int,PRIMARY KEY(notification,attempt));
CREATE TABLE alerts(ticket int PRIMARY KEY REFERENCES tickets, responder text,deadline int,acknowledged boolean DEFAULT false);
ALTER TABLE customers ADD delivery_failure boolean DEFAULT false;
