-- 3.3.3 歷史報名資格符合情況分析（唯讀）
-- 執行環境：teacher_selection_bench；先單獨執行 SELECT current_database(); 確認連線。
-- 用途：還原每筆報名當時的履歷，依場次目前儲存的三個資格旗標統計符合率及例外。
-- 決策價值：資格審查一致性、資料品質；不能推論未成功報名者或全部潛在考生。
-- 使用表：exam_session, exam_application, candidate_education, candidate_cte,
--          teacher_certificate, subject（Query B 顯示科目名稱）。
-- 分析口徑（待後端組員確認與實際審查規則一致）：
--   教師證：同報考科目，報名時有效，issue_date 不晚於報名日期。
--   CTE：任一科有效的修畢證明；若需同科，在兩個 CTE 區塊的 cte 子查詢加上 AND c.subject_id = a.subject_id。
--   學歷：學士/碩士/博士且畢業，畢業年月不晚於報名年月；不含副學士。
--   畢業年月只有月精度；同月無法確認實際畢業日。此處不額外限制學分或教師證種類。
--   只還原履歷，場次資格旗標無歷史版本；如曾變更，無法還原當時要求。

-- Query A：依三個資格旗標組合統計（不是依場次名稱猜測甄選類型）。
-- 無報名的資格組合保留，符合率為 NULL。
WITH historical AS (
    SELECT
        a.application_id,
        a.session_id,
        a.subject_id,
        a.applied_at,
        s.require_teaching_cert,
        s.require_cte,
        s.require_bachelor,
        EXISTS (
            SELECT 1
            FROM public.teacher_certificate AS t
            WHERE t.candidate_id = a.candidate_id
              AND t.subject_id = a.subject_id
              AND t.created_at <= a.applied_at
              AND (t.deleted_at IS NULL OR a.applied_at < t.deleted_at)
              AND t.issue_date <= a.applied_at::date
        ) AS has_teaching_cert,
        EXISTS (
            SELECT 1
            FROM public.candidate_cte AS c
            WHERE c.candidate_id = a.candidate_id
              AND c.created_at <= a.applied_at
              AND (c.deleted_at IS NULL OR a.applied_at < c.deleted_at)
        ) AS has_cte,
        EXISTS (
            SELECT 1
            FROM public.candidate_education AS e
            WHERE e.candidate_id = a.candidate_id
              AND e.created_at <= a.applied_at
              AND (e.deleted_at IS NULL OR a.applied_at < e.deleted_at)
              AND e.degree_level IN ('學士', '碩士', '博士')
              AND e.edu_status = '畢業'
              AND e.graduation_year_month <= to_char(a.applied_at, 'YYYYMM')
        ) AS has_bachelor
    FROM public.exam_application AS a
    JOIN public.exam_session AS s ON s.session_id = a.session_id
    WHERE current_database() = 'teacher_selection_bench'
), evaluated AS (
    SELECT
        historical.*,
        (NOT require_teaching_cert OR has_teaching_cert)
        AND (NOT require_cte OR has_cte)
        AND (NOT require_bachelor OR has_bachelor) AS is_eligible
    FROM historical
)
SELECT
    s.require_teaching_cert,
    s.require_cte,
    s.require_bachelor,
    COUNT(DISTINCT s.session_id) AS session_count,
    COUNT(e.application_id) AS application_count,
    COUNT(*) FILTER (WHERE e.has_teaching_cert) AS has_cert_count,
    COUNT(*) FILTER (WHERE e.has_cte) AS has_cte_count,
    COUNT(*) FILTER (WHERE e.has_bachelor) AS has_bachelor_count,
    COUNT(*) FILTER (
        WHERE s.require_teaching_cert AND NOT e.has_teaching_cert
    ) AS missing_required_cert_count,
    COUNT(*) FILTER (
        WHERE s.require_cte AND NOT e.has_cte
    ) AS missing_required_cte_count,
    COUNT(*) FILTER (
        WHERE s.require_bachelor AND NOT e.has_bachelor
    ) AS missing_required_bachelor_count,
    COUNT(*) FILTER (WHERE e.is_eligible) AS eligible_count,
    COUNT(*) FILTER (WHERE NOT e.is_eligible) AS ineligible_count,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE e.is_eligible)
        / NULLIF(COUNT(e.application_id), 0), 2
    ) AS eligibility_rate_pct
FROM public.exam_session AS s
LEFT JOIN evaluated AS e ON e.session_id = s.session_id
WHERE current_database() = 'teacher_selection_bench'
GROUP BY s.require_teaching_cert, s.require_cte, s.require_bachelor
ORDER BY s.require_teaching_cert DESC, s.require_cte DESC, s.require_bachelor DESC;

-- Query B：列出需人工複核的報名紀錄（不輸出姓名、身分證字號）。
-- 同一筆可能缺少多個必要資格。零筆可能表示全部符合，也可能表示沒有報名資料；須搭配 A。
WITH historical AS (
    SELECT
        a.application_id,
        a.session_id,
        a.subject_id,
        a.applied_at,
        s.require_teaching_cert,
        s.require_cte,
        s.require_bachelor,
        EXISTS (
            SELECT 1
            FROM public.teacher_certificate AS t
            WHERE t.candidate_id = a.candidate_id
              AND t.subject_id = a.subject_id
              AND t.created_at <= a.applied_at
              AND (t.deleted_at IS NULL OR a.applied_at < t.deleted_at)
              AND t.issue_date <= a.applied_at::date
        ) AS has_teaching_cert,
        EXISTS (
            SELECT 1
            FROM public.candidate_cte AS c
            WHERE c.candidate_id = a.candidate_id
              AND c.created_at <= a.applied_at
              AND (c.deleted_at IS NULL OR a.applied_at < c.deleted_at)
        ) AS has_cte,
        EXISTS (
            SELECT 1
            FROM public.candidate_education AS e
            WHERE e.candidate_id = a.candidate_id
              AND e.created_at <= a.applied_at
              AND (e.deleted_at IS NULL OR a.applied_at < e.deleted_at)
              AND e.degree_level IN ('學士', '碩士', '博士')
              AND e.edu_status = '畢業'
              AND e.graduation_year_month <= to_char(a.applied_at, 'YYYYMM')
        ) AS has_bachelor
    FROM public.exam_application AS a
    JOIN public.exam_session AS s ON s.session_id = a.session_id
    WHERE current_database() = 'teacher_selection_bench'
), evaluated AS (
    SELECT
        historical.*,
        (NOT require_teaching_cert OR has_teaching_cert)
        AND (NOT require_cte OR has_cte)
        AND (NOT require_bachelor OR has_bachelor) AS is_eligible
    FROM historical
)
SELECT
    e.application_id,
    e.session_id,
    s.session_name,
    e.subject_id,
    sub.subject_name,
    e.applied_at,
    e.require_teaching_cert,
    e.has_teaching_cert,
    e.require_cte,
    e.has_cte,
    e.require_bachelor,
    e.has_bachelor,
    concat_ws('、',
        CASE WHEN e.require_teaching_cert AND NOT e.has_teaching_cert THEN '教師證' END,
        CASE WHEN e.require_cte AND NOT e.has_cte THEN '師資職前教育證明' END,
        CASE WHEN e.require_bachelor AND NOT e.has_bachelor THEN '大學學歷' END
    ) AS missing_requirements
FROM evaluated AS e
JOIN public.exam_session AS s ON s.session_id = e.session_id
JOIN public.subject AS sub ON sub.subject_id = e.subject_id
WHERE NOT e.is_eligible
ORDER BY e.session_id, e.subject_id, e.application_id;

-- Query C：純 VALUES 邊界測試；不新增任何實際資料。
WITH test_cases(label, created_at, deleted_at, applied_at, expected) AS (
    VALUES
        ('報名前建立且未刪除', TIMESTAMP '2026-09-01 09:00', NULL::timestamp, TIMESTAMP '2026-09-10 10:00', TRUE),
        ('報名後才刪除', TIMESTAMP '2026-09-01 09:00', TIMESTAMP '2026-10-01 09:00', TIMESTAMP '2026-09-10 10:00', TRUE),
        ('報名後才建立', TIMESTAMP '2026-09-15 09:00', NULL::timestamp, TIMESTAMP '2026-09-10 10:00', FALSE),
        ('報名前已刪除', TIMESTAMP '2026-09-01 09:00', TIMESTAMP '2026-09-09 09:00', TIMESTAMP '2026-09-10 10:00', FALSE),
        ('剛建立即報名', TIMESTAMP '2026-09-10 10:00', NULL::timestamp, TIMESTAMP '2026-09-10 10:00', TRUE),
        ('刪除時刻恰為報名時刻', TIMESTAMP '2026-09-01 09:00', TIMESTAMP '2026-09-10 10:00', TIMESTAMP '2026-09-10 10:00', FALSE)
), checked AS (
    SELECT *, created_at <= applied_at
        AND (deleted_at IS NULL OR applied_at < deleted_at) AS actual
    FROM test_cases
)
SELECT label, expected, actual, actual = expected AS test_passed
FROM checked;
