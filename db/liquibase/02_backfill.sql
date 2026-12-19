--liquibase formatted sql

--changeset atlaspay:04-backfill-transactions splitStatements:false
BEGIN
    LOOP
        UPDATE transactions
        SET amount_minor  = NVL(amount_minor, ROUND(amount * 100)),
            currency_code = NVL(currency_code, 'MAD'),
            fee_minor     = NVL(fee_minor, 0)
        WHERE (amount_minor IS NULL OR currency_code IS NULL OR fee_minor IS NULL)
          AND ROWNUM <= 5000;

        EXIT WHEN SQL%ROWCOUNT = 0;
        COMMIT;
    END LOOP;
END;
/
--rollback SELECT 1 FROM dual;