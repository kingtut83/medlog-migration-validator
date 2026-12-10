-- Target schema for the migrated medical logistics inventory.
-- Runs automatically the first time the postgres container starts.

CREATE TABLE IF NOT EXISTS migrated_item (
    record_id             VARCHAR(20)    PRIMARY KEY,
    batch_id              VARCHAR(64)    NOT NULL,
    nsn                   CHAR(16)       NOT NULL,
    item_description      VARCHAR(255)   NOT NULL,
    unit_of_issue         CHAR(2)        NOT NULL,
    quantity_on_hand      BIGINT         NOT NULL CHECK (quantity_on_hand >= 0),
    unit_price            NUMERIC(12, 2) NOT NULL CHECK (unit_price > 0),
    lot_number            VARCHAR(40),
    expiration_date       DATE,
    site_dodaac           CHAR(6)        NOT NULL,
    last_transaction_date DATE,
    loaded_at             TIMESTAMPTZ    NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_item_site ON migrated_item (site_dodaac);
CREATE INDEX IF NOT EXISTS ix_item_nsn  ON migrated_item (nsn);
CREATE INDEX IF NOT EXISTS ix_item_exp  ON migrated_item (expiration_date);

CREATE TABLE IF NOT EXISTS batch_run (
    batch_id          VARCHAR(64) PRIMARY KEY,
    received_at       TIMESTAMPTZ NOT NULL,
    total_records     INTEGER     NOT NULL,
    accepted_records  INTEGER     NOT NULL,
    rejected_records  INTEGER     NOT NULL,
    warning_count     INTEGER     NOT NULL
);

-- Metadata management: a column-level data dictionary for the target schema.
CREATE TABLE IF NOT EXISTS data_dictionary (
    table_name     VARCHAR(64),
    column_name    VARCHAR(64),
    business_name  VARCHAR(128),
    definition     TEXT,
    source_field   VARCHAR(64),
    steward        VARCHAR(64),
    PRIMARY KEY (table_name, column_name)
);

INSERT INTO data_dictionary VALUES
 ('migrated_item','nsn','National Stock Number','13-digit NATO stock number, stored with dashes (FSC-NCB-serial)','nsn','Catalog'),
 ('migrated_item','unit_of_issue','Unit of Issue','Standard 2-letter code for how the item is issued (EA, BX, CS ...)','unit_of_issue','Catalog'),
 ('migrated_item','quantity_on_hand','Quantity on Hand','Count of units of issue physically on hand at the site','quantity_on_hand','Inventory'),
 ('migrated_item','unit_price','Unit Price','Standard price per unit of issue, USD','unit_price','Finance'),
 ('migrated_item','site_dodaac','Site DODAAC','DoD Activity Address Code of the holding activity','site_dodaac','Inventory'),
 ('migrated_item','expiration_date','Expiration Date','Manufacturer expiration for dated / potency items','expiration_date','Quality')
ON CONFLICT DO NOTHING;

-- Reporting views (point Metabase / Power BI / BusinessObjects at these).
CREATE OR REPLACE VIEW v_batch_quality AS
SELECT batch_id, received_at, total_records, accepted_records, rejected_records,
       ROUND(100.0 * rejected_records / NULLIF(total_records, 0), 2) AS reject_pct
FROM batch_run;

CREATE OR REPLACE VIEW v_expiring_inventory AS
SELECT site_dodaac, nsn, item_description, lot_number, expiration_date,
       quantity_on_hand, quantity_on_hand * unit_price AS extended_value,
       expiration_date - CURRENT_DATE AS days_to_expire
FROM migrated_item
WHERE expiration_date < CURRENT_DATE + INTERVAL '90 days';
