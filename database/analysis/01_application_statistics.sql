-- 3.3.1 各場次、各科報名概況與競爭程度分析
-- PostgreSQL：teacher_selection_bench
-- 唯讀查詢；執行前請另行確認 SELECT current_database();
-- 繳費率：無人報名時為 NULL（未定義），並非 0%。
-- 繳費後競爭倍率不代表實際到考競爭倍率。

SELECT
    q.session_id,
    s.session_name,
    q.subject_id,
    sub.subject_name,
    q.quota,
    COUNT(a.application_id) AS application_count,
    COUNT(a.application_id) FILTER (
        WHERE a.is_paid = TRUE
    ) AS paid_count,
    COUNT(a.application_id) FILTER (
        WHERE a.is_paid = FALSE
    ) AS unpaid_count,
    ROUND(
        100.0 * COUNT(a.application_id) FILTER (
            WHERE a.is_paid = TRUE
        ) / NULLIF(COUNT(a.application_id), 0),
        2
    ) AS payment_rate_pct,
    ROUND(
        COUNT(a.application_id)::numeric / q.quota,
        2
    ) AS application_ratio,
    ROUND(
        (COUNT(a.application_id) FILTER (
            WHERE a.is_paid = TRUE
        ))::numeric / q.quota,
        2
    ) AS paid_application_ratio
FROM session_subject_quota AS q
JOIN exam_session AS s
    ON q.session_id = s.session_id
JOIN subject AS sub
    ON q.subject_id = sub.subject_id
LEFT JOIN exam_application AS a
    ON q.session_id = a.session_id
    AND q.subject_id = a.subject_id
GROUP BY
    q.session_id,
    s.session_name,
    q.subject_id,
    sub.subject_name,
    q.quota
ORDER BY
    q.session_id,
    paid_application_ratio DESC,
    application_ratio DESC,
    q.subject_id;
