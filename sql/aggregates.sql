USE coding_db;
SELECT status, COUNT(*) AS encounters, COALESCE(AVG(DATEDIFF(discharge_date, admit_date)),0) AS avg_los FROM encounter GROUP BY status HAVING COUNT(*) >= 0;
SELECT CASE WHEN status='grouped' THEN 'complete' ELSE 'in_progress' END AS workflow, COUNT(*) AS total FROM encounter GROUP BY workflow;
