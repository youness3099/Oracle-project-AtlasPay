-- 1) Drop constraints zaydin dyal Contract (bach V1 + Liquibase update y'khedmo clean)
ALTER TABLE transactions DROP CONSTRAINT chk_tx_currency;
ALTER TABLE transactions DROP CONSTRAINT chk_tx_fee_minor;
ALTER TABLE transactions DROP CONSTRAINT chk_tx_amount_minor;
ALTER TABLE transactions MODIFY (amount_minor NULL, currency_code NULL, fee_minor NULL);

-- 2) Rja3 column amount l'9dima
ALTER TABLE transactions ADD (amount NUMBER(12,2));

-- 3) 3ammer amount mn amount_minor (b nafs FX rates)
UPDATE transactions
SET amount = ROUND(
  (amount_minor / 100) *
  CASE UPPER(TRIM(currency_code))
    WHEN 'EUR' THEN 10.80
    WHEN 'USD' THEN 10.00
    ELSE 1.00
  END,
  2
);
COMMIT;

-- 4) Rja3 trigger trg_tx_sync_amount (sync V1 <-> V2)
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

-- 5) Msah changesets 05, 06, 07 mn DATABASECHANGELOG bach liquibase update y'3awd y'executi Contract live!
DELETE FROM databasechangelog
WHERE id IN ('05-contract-constraints', '06-drop-legacy-trigger', '07-drop-legacy-amount');
COMMIT;