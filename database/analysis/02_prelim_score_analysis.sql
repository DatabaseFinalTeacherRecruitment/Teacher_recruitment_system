-- 3.3.2 各場次、各科初試成績與分數分布分析
-- 用途：統計初試成績、通過率及 10 級分數分布。
-- 決策價值：供命題、初試門檻及考生成績分析參考。
-- 使用資料表：exam_session, subject, session_subject_quota, exam_application。

-- Query A：各場次各科初試成績統計
SELECT
    q.session_id,
    s.session_name,
    q.subject_id,
    sub.subject_name,
    MIN(a.prelim_score) FILTER (
    WHERE a.prelim_result = '通過'
    ) AS actual_cutoff_score,
    COUNT(a.application_id) AS application_count,
    COUNT(a.prelim_score) AS scored_count,
    ROUND(AVG(a.prelim_score), 2) AS avg_score,
    ROUND(STDDEV_SAMP(a.prelim_score), 2) AS stddev_score,
    MIN(a.prelim_score) AS min_score,
    MAX(a.prelim_score) AS max_score,
    COUNT(a.prelim_result) AS result_count,
    COUNT(a.application_id) FILTER (
        WHERE a.prelim_result = '通過'
    ) AS passed_count,
    COUNT(a.application_id) FILTER (
        WHERE a.prelim_result = '未通過'
    ) AS failed_count,
    ROUND(
        100.0 * COUNT(a.application_id) FILTER (
            WHERE a.prelim_result = '通過'
        ) / NULLIF(COUNT(a.prelim_result), 0),
        2
    ) AS pass_rate_pct
FROM session_subject_quota AS q
JOIN exam_session AS s ON s.session_id = q.session_id
JOIN subject AS sub ON sub.subject_id = q.subject_id
LEFT JOIN exam_application AS a
    ON a.session_id = q.session_id
    AND a.subject_id = q.subject_id
GROUP BY q.session_id, s.session_name, q.subject_id,
         sub.subject_name
ORDER BY q.session_id, avg_score DESC NULLS LAST, q.subject_id;

-- Query B：每個場次、科目都保留完整的 10 個區間（包含零筆的區間）。
-- [0,10), [10,20), ... , [80,90), [90,100]。
-- width_bucket(100, 0, 100, 10) 原為 11，LEAST 將其歸入第 10 級。
WITH score_bins AS (
    SELECT
        session_id,
        subject_id,
        LEAST(width_bucket(prelim_score, 0, 100, 10), 10) AS bucket_no,
        COUNT(*) AS score_count
    FROM exam_application
    WHERE prelim_score IS NOT NULL
    GROUP BY session_id, subject_id,
             LEAST(width_bucket(prelim_score, 0, 100, 10), 10)
), distribution AS (
    SELECT
        q.session_id,
        s.session_name,
        q.subject_id,
        sub.subject_name,
        b.bucket_no,
        CASE
            WHEN b.bucket_no = 10 THEN '[90, 100]'
            ELSE '[' || ((b.bucket_no - 1) * 10)::text
                 || ', ' || (b.bucket_no * 10)::text || ')'
        END AS score_range,
        COALESCE(sb.score_count, 0) AS score_count
    FROM session_subject_quota AS q
    JOIN exam_session AS s ON s.session_id = q.session_id
    JOIN subject AS sub ON sub.subject_id = q.subject_id
    CROSS JOIN generate_series(1, 10) AS b(bucket_no)
    LEFT JOIN score_bins AS sb
        ON sb.session_id = q.session_id
        AND sb.subject_id = q.subject_id
        AND sb.bucket_no = b.bucket_no
)
SELECT
    session_id,
    session_name,
    subject_id,
    subject_name,
    bucket_no,
    score_range,
    score_count,
    SUM(score_count) OVER (
        PARTITION BY session_id, subject_id
    ) AS total_scored_count,
    ROUND(
        100.0 * score_count / NULLIF(
            SUM(score_count) OVER (PARTITION BY session_id, subject_id), 0
        ), 2
    ) AS score_percentage
FROM distribution
ORDER BY session_id, subject_id, bucket_no;
