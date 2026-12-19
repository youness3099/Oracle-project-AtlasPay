--liquibase formatted sql

--changeset atlaspay:01-expand-columns
ALTER TABLE transactions ADD (
    amount_minor    NUMBER(15),
    currency_code   CHAR(3)      DEFAULT 'MAD',
    fee_minor       NUMBER(15)   DEFAULT 0,
    idempotency_key VARCHAR2(64)
);
--rollback ALTER TABLE transactions DROP (amount_minor, currency_code, fee_minor, idempotency_key);

--changeset atlaspay:02-expand-constraints
ALTER TABLE transactions ADD CONSTRAINT uq_tx_idempotency UNIQUE (idempotency_key);
--rollback ALTER TABLE transactions DROP CONSTRAINT uq_tx_idempotency;

--changeset atlaspay:03-sync-trigger splitStatements:false
-- Keeps legacy amount and new amount_minor aligned while V1 and V2 coexist
CREATE OR REPLACE TRIGGER trg_tx_sync_amount
BEFORE INSERT OR UPDATE ON transactions
FOR EACH ROW
DECLARE
    v_rate NUMBER := 1.0;
BEGIN
    IF :NEW.amount_minor IS NULL AND :NEW.amount IS NOT NULL THEN
        :NEW.amount_minor := ROUND(:NEW.amount * 100);
    ELSIF :NEW.amount IS NULL AND :NEW.amount_minor IS NOT NULL THEN
        IF UPPER(TRIM(NVL(:NEW.currency_code, 'MAD'))) = 'EUR' THEN
            v_rate := 10.80;
        ELSIF UPPER(TRIM(NVL(:NEW.currency_code, 'MAD'))) = 'USD' THEN
            v_rate := 10.00;
        END IF;
        :NEW.amount := ROUND((:NEW.amount_minor / 100) * v_rate, 2);
    END IF;
END;
/
--rollback DROP TRIGGER trg_tx_sync_amount;