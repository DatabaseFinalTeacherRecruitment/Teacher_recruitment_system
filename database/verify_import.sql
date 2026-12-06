-- 0. 務必確認連線的是哪個資料庫。
SELECT current_database() AS database_name, current_user AS login_user;

-- 1. 各表筆數（重新匯入完成後：帳號 1000、科目 43、報名 1460）。
SELECT 'candidate_account' AS table_name, COUNT(*) AS row_count FROM candidate_account
UNION ALL SELECT 'candidate_profile', COUNT(*) FROM candidate_profile
UNION ALL SELECT 'candidate_education', COUNT(*) FROM candidate_education
UNION ALL SELECT 'candidate_cte', COUNT(*) FROM candidate_cte
UNION ALL SELECT 'teacher_certificate', COUNT(*) FROM teacher_certificate
UNION ALL SELECT 'candidate_experience', COUNT(*) FROM candidate_experience
UNION ALL SELECT 'admin_user', COUNT(*) FROM admin_user
UNION ALL SELECT 'subject', COUNT(*) FROM subject
UNION ALL SELECT 'exam_session', COUNT(*) FROM exam_session
UNION ALL SELECT 'session_subject_quota', COUNT(*) FROM session_subject_quota
UNION ALL SELECT 'exam_application', COUNT(*) FROM exam_application
UNION ALL SELECT 'application_coi_declaration', COUNT(*) FROM application_coi_declaration;

-- 2. 重要業務條件（所有 *_error、*_invalid、*_missing 預期為 0）。
WITH qualified AS (
    SELECT DISTINCT candidate_id
    FROM candidate_education
    WHERE degree_level IN ('學士', '副學士')
      AND edu_status = '畢業'
      AND graduation_year_month < '202609'
),
latest_profile_ids AS (
    SELECT DISTINCT candidate_id FROM candidate_profile
)
SELECT
    (SELECT COUNT(*) FROM candidate_account WHERE
         LEFT(password_hash, 4) NOT IN ('$2a$', '$2b$', '$2x$', '$2y$')
         OR LENGTH(password_hash) <> 60
         OR SUBSTRING(password_hash FROM 5 FOR 2) !~ '^[0-9]{2}$'
    ) AS bad_bcrypt_hashes,
    (SELECT COUNT(*) FROM candidate_profile
     WHERE gender = '女' AND military_status <> '免役') AS female_military_errors,
    (SELECT COUNT(*) FROM candidate_account a
     WHERE NOT EXISTS (SELECT 1 FROM qualified q WHERE q.candidate_id = a.candidate_id)) AS unqualified_degree_candidates,
    (SELECT COUNT(*) FROM candidate_account a
     WHERE NOT EXISTS (SELECT 1 FROM latest_profile_ids p WHERE p.candidate_id = a.candidate_id)) AS missing_profile_candidates,
    (SELECT COUNT(*) FROM subject) AS subject_count,
    (SELECT COUNT(*) FROM subject WHERE subject_id IN ('CI', 'PH', 'CE')) AS obsolete_subject_codes,
    (SELECT COUNT(*) FROM exam_application a
     WHERE a.is_paid = FALSE AND (
         a.ticket_number IS NOT NULL OR a.prelim_score IS NOT NULL
         OR a.prelim_result IS NOT NULL OR a.is_secondary_qualified = TRUE
         OR a.secondary_score IS NOT NULL OR a.secondary_result IS NOT NULL
     )) AS unpaid_exam_errors,
    (SELECT COUNT(*) FROM exam_application a
     WHERE a.remarks LIKE '%實習教師身分報考%'
       AND EXISTS (SELECT 1 FROM teacher_certificate t WHERE t.candidate_id = a.candidate_id)
    ) AS intern_has_certificate_errors;

-- 3. 報名場次及查詢、考試日期的上下限（含 2026/11/28 全天）。
SELECT COUNT(*) AS invalid_session_count
FROM exam_session
WHERE inquiry_start_at < TIMESTAMP '2026-08-20 00:00:00'
   OR inquiry_end_at >= TIMESTAMP '2026-11-29 00:00:00'
   OR registration_start_at < TIMESTAMP '2026-08-20 00:00:00'
   OR registration_end_at >= TIMESTAMP '2026-11-29 00:00:00'
   OR prelim_exam_date < DATE '2026-08-20'
   OR prelim_exam_date > DATE '2026-11-28'
   OR secondary_exam_date < DATE '2026-08-20'
   OR secondary_exam_date > DATE '2026-11-28';

-- 4. 每筆報名都必須落在該場次的報名起訖時間內。
SELECT COUNT(*) AS invalid_application_time_count
FROM exam_application a
JOIN exam_session s ON s.session_id = a.session_id
WHERE a.applied_at < s.registration_start_at
   OR a.applied_at > s.registration_end_at;

-- 5. 報名快照版本應存在；不可將「最新版本」當成「報名版本」。
SELECT COUNT(*) AS invalid_profile_version_count
FROM exam_application a
LEFT JOIN candidate_profile p
  ON p.candidate_id = a.candidate_id AND p.version = a.profile_version
WHERE p.candidate_id IS NULL;

-- 6. 只有副學士而沒有學士者，不能報 require_bachelor=true 的場次。
SELECT COUNT(*) AS associate_only_in_bachelor_required_session
FROM exam_application a
JOIN exam_session s ON s.session_id = a.session_id
WHERE s.require_bachelor = TRUE
  AND NOT EXISTS (
      SELECT 1 FROM candidate_education e
      WHERE e.candidate_id = a.candidate_id
        AND e.degree_level = '學士' AND e.edu_status = '畢業'
        AND e.graduation_year_month < '202609'
  );

-- 7. 報名時要求教師證的場次，考生需具有該科教師證。
SELECT COUNT(*) AS required_teacher_certificate_missing
FROM exam_application a
JOIN exam_session s ON s.session_id = a.session_id
WHERE s.require_teaching_cert = TRUE
  AND NOT EXISTS (
      SELECT 1 FROM teacher_certificate t
      WHERE t.candidate_id = a.candidate_id
        AND t.subject_id = a.subject_id
        AND (t.deleted_at IS NULL OR t.deleted_at > a.applied_at)
  );

-- 8. 同場次不得重複報名；正取人數不得超過名額。
SELECT COUNT(*) AS duplicate_candidate_session_count
FROM (
    SELECT candidate_id, session_id
    FROM exam_application
    GROUP BY candidate_id, session_id HAVING COUNT(*) > 1
) duplicates;

SELECT q.session_id, q.subject_id, q.quota,
       COUNT(a.application_id) FILTER (WHERE a.secondary_result = '正取') AS admitted_count
FROM session_subject_quota q
LEFT JOIN exam_application a
  ON a.session_id = q.session_id AND a.subject_id = q.subject_id
GROUP BY q.session_id, q.subject_id, q.quota
HAVING COUNT(a.application_id) FILTER (WHERE a.secondary_result = '正取') > q.quota;
-- 上面的結果預期沒有任何列。

-- 9. 觀察 43 科完整的報名分布。
SELECT s.subject_id, s.subject_name,
       COUNT(DISTINCT q.session_id) AS session_count,
       COUNT(a.application_id) AS application_count
FROM subject s
LEFT JOIN session_subject_quota q ON q.subject_id = s.subject_id
LEFT JOIN exam_application a
       ON a.session_id = q.session_id AND a.subject_id = q.subject_id
GROUP BY s.subject_id, s.subject_name
ORDER BY s.subject_id;

-- 10. 抽查歷史履歷的報名版本和報考科目。
SELECT a.application_id, a.candidate_id,
       p.last_name || p.first_name AS candidate_name,
       a.session_id, s.subject_name, a.profile_version,
       a.is_paid, a.applied_at, a.prelim_result, a.secondary_result
FROM exam_application a
JOIN candidate_profile p
  ON p.candidate_id = a.candidate_id AND p.version = a.profile_version
JOIN subject s ON s.subject_id = a.subject_id
ORDER BY a.application_id
LIMIT 20;
