USE coding_db;
SELECT e.enc_id FROM encounter e WHERE EXISTS (SELECT 1 FROM code_set cs WHERE cs.effective_from<=e.dos AND cs.effective_to>=e.dos);
SELECT e.enc_id FROM encounter e WHERE EXISTS (SELECT 1 FROM `query` q WHERE q.enc_id=e.enc_id AND q.status='open');
WITH monthly AS (SELECT DATE_FORMAT(dos,'%Y-%m') AS month, COUNT(*) AS total FROM encounter GROUP BY DATE_FORMAT(dos,'%Y-%m')) SELECT month,total FROM monthly ORDER BY month;
