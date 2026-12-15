USE coding_db;
SELECT e.enc_id,n.note_id FROM encounter e INNER JOIN note n ON n.enc_id=e.enc_id;
SELECT e.enc_id FROM encounter e LEFT JOIN suggestion s ON s.enc_id=e.enc_id AND s.status='pending' WHERE s.sugg_id IS NULL;
SELECT c.code_set_id,c.code,related.code FROM `code` c JOIN `code` related ON related.code_set_id=c.code_set_id AND related.code<>c.code AND LEFT(related.code,3)=LEFT(c.code,3);
