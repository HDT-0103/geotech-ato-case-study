-- Devices used by more than one distinct customer.
-- Works in SQLite and DuckDB; expects a table `transactions` loaded from
-- data/transactions.csv (src/run_sql.py does this with stdlib sqlite3).
SELECT
    device_id,
    COUNT(DISTINCT customer)                 AS n_customers,
    GROUP_CONCAT(DISTINCT customer)          AS customers,
    COUNT(*)                                 AS n_transactions,
    GROUP_CONCAT(tx_id)                      AS tx_ids,
    MIN(timestamp)                           AS first_seen,
    MAX(timestamp)                           AS last_seen
FROM transactions
GROUP BY device_id
HAVING COUNT(DISTINCT customer) > 1
ORDER BY n_customers DESC, n_transactions DESC;
