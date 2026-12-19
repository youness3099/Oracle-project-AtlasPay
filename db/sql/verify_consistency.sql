SELECT
    COUNT(*) AS total_rows,
    SUM(CASE WHEN amount_minor IS NULL THEN 1 ELSE 0 END) AS null_amount_minor,
    SUM(CASE WHEN currency_code IS NULL THEN 1 ELSE 0 END) AS null_currency,
    SUM(CASE WHEN fee_minor IS NULL THEN 1 ELSE 0 END) AS null_fee
FROM transactions;

SELECT
    COUNT(*) AS mad_mismatches
FROM transactions
WHERE TRIM(currency_code) = 'MAD'
  AND amount_minor <> ROUND(amount * 100);

SELECT id, author, filename, dateexecuted FROM databasechangelog ORDER BY orderexecuted;