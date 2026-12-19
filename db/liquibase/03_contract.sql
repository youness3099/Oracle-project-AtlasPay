--liquibase formatted sql

--changeset atlaspay:05-contract-constraints
ALTER TABLE transactions MODIFY (
    amount_minor  NOT NULL,
    currency_code NOT NULL,
    fee_minor     NOT NULL
);
ALTER TABLE transactions ADD CONSTRAINT chk_tx_amount_minor CHECK (amount_minor > 0);
ALTER TABLE transactions ADD CONSTRAINT chk_tx_fee_minor CHECK (fee_minor >= 0);
ALTER TABLE transactions ADD CONSTRAINT chk_tx_currency CHECK (currency_code IN ('MAD', 'EUR', 'USD'));
--rollback ALTER TABLE transactions DROP CONSTRAINT chk_tx_currency;
--rollback ALTER TABLE transactions DROP CONSTRAINT chk_tx_fee_minor;
--rollback ALTER TABLE transactions DROP CONSTRAINT chk_tx_amount_minor;
--rollback ALTER TABLE transactions MODIFY (amount_minor NULL, currency_code NULL, fee_minor NULL);

--changeset atlaspay:06-drop-legacy-trigger splitStatements:false
BEGIN
    EXECUTE IMMEDIATE 'DROP TRIGGER trg_tx_sync_amount';
EXCEPTION
    WHEN OTHERS THEN
        IF SQLCODE != -4080 THEN
            RAISE;
        END IF;
END;
/
--rollback SELECT 1 FROM dual;

--changeset atlaspay:07-drop-legacy-amount
ALTER TABLE transactions DROP COLUMN amount;
--rollback ALTER TABLE transactions ADD (amount NUMBER(12,2));