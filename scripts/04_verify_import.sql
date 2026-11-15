-- 在 VS Code PostgreSQL SQL Editor 執行這些查詢（只讀取，不更改資料）
SELECT COUNT(*) AS candidate_count FROM candidate_account; -- 1000
SELECT COUNT(*) AS profile_versions FROM candidate_profile;  -- 1093
SELECT COUNT(*) AS education_rows FROM candidate_education;  -- 2396
SELECT COUNT(*) AS applications FROM exam_application;       -- 1410
SELECT COUNT(*) AS coi_declarations FROM application_coi_declaration; -- 6
SELECT COUNT(*) AS subjects_you_inserted FROM subject; -- 13

-- 是否有明文密碼混入：預期 bad_hash_count = 0
SELECT COUNT(*) AS bad_hash_count
FROM candidate_account
WHERE password_hash !~ '^\$2[abxy]\$[0-9]{2}\$';

-- 類別分佈
SELECT gender, COUNT(DISTINCT candidate_id)
FROM candidate_profile WHERE version = 1 GROUP BY gender;

SELECT has_special_edu_credits, COUNT(*)
FROM candidate_cte GROUP BY has_special_edu_credits;

-- 確認女性兵役：應為 0
SELECT COUNT(*) AS unexpected_female_military_status
FROM candidate_profile
WHERE gender = '女' AND military_status <> '免役';

-- 逐筆對應考生、履歷版本、場次、科別與考試結果
SELECT a.application_id, p.last_name || p.first_name AS candidate_name,
       a.session_id, s.subject_name, a.prelim_result, a.secondary_result
FROM exam_application a
JOIN candidate_profile p ON p.candidate_id=a.candidate_id AND p.version=a.profile_version
JOIN subject s ON s.subject_id=a.subject_id
ORDER BY a.application_id LIMIT 20;

-- 博士生是否有碩士學歷（應為 0），在學博士亦需曾有碩士教育記錄
SELECT COUNT(*) AS doctorate_without_master
FROM candidate_education d
WHERE d.degree_level='博士'
 AND NOT EXISTS (SELECT 1 FROM candidate_education m
                 WHERE m.candidate_id=d.candidate_id AND m.degree_level='碩士');

-- 查看某科某場錄取人數與員額
SELECT a.session_id, a.subject_id, q.quota,
 COUNT(*) FILTER (WHERE a.secondary_result='正取') AS admitted_count
FROM exam_application a
JOIN session_subject_quota q ON a.session_id=q.session_id AND a.subject_id=q.subject_id
GROUP BY a.session_id, a.subject_id, q.quota
ORDER BY a.session_id, a.subject_id;
