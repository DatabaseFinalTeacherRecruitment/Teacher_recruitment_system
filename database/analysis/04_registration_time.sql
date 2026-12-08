-- 3.3.4 報名時間分布與尖峰分析
-- 用途：各場次報名時段、最後 72 小時報名比例、每日及尖峰報名量。
-- 決策價值：協助安排報名期間的行政人力及系統資源。
-- 使用表：public.exam_session、public.exam_application。
-- 報名期間採閉區間 [registration_start_at, registration_end_at]。
-- 分析所有已儲存報名紀錄（不區分是否繳費）；期間外資料獨立統計。
-- 依目前場次設定計算，若報名期限曾修改，無法完全還原舊期限。
-- pgAdmin 請先確認資料庫及報名筆數，再分別選取 Query A~D 執行。

SELECT current_database() AS connected_database;

-- ================================================================
-- Query A：各場次報名概況與最後 72 小時報名比例
-- ================================================================
WITH session_stats AS (
    SELECT
        s.session_id,
        s.session_name,
        s.registration_start_at,
        s.registration_end_at,
        GREATEST(s.registration_start_at,
                 s.registration_end_at - INTERVAL '72 hours') AS late_start_at,
        COUNT(a.application_id) AS total_applications,
        COUNT(a.application_id) FILTER (
            WHERE a.applied_at BETWEEN s.registration_start_at
                                   AND s.registration_end_at
        ) AS valid_applications,
        COUNT(a.application_id) FILTER (
            WHERE a.applied_at >= GREATEST(s.registration_start_at,
                          s.registration_end_at - INTERVAL '72 hours')
              AND a.applied_at <= s.registration_end_at
        ) AS last_72h_count,
        COUNT(a.application_id) FILTER (
            WHERE a.applied_at < s.registration_start_at
        ) AS before_start_count,
        COUNT(a.application_id) FILTER (
            WHERE a.applied_at > s.registration_end_at
        ) AS after_deadline_count
    FROM public.exam_session AS s
    LEFT JOIN public.exam_application AS a
        ON a.session_id = s.session_id
    WHERE current_database() = 'teacher_selection_bench'
    GROUP BY s.session_id, s.session_name,
             s.registration_start_at, s.registration_end_at
)
SELECT
    session_id, session_name,
    registration_start_at, registration_end_at, late_start_at,
    total_applications, valid_applications,
    valid_applications - last_72h_count AS earlier_count,
    last_72h_count,
    ROUND(100.0 * last_72h_count / NULLIF(valid_applications, 0), 2)
        AS last_72h_pct,
    before_start_count, after_deadline_count,
    before_start_count + after_deadline_count AS outside_period_count
FROM session_stats
ORDER BY session_id;

-- ================================================================
-- Query B：每日報名量與累積報名量
-- 補齊完整報名日曆；未來日期的 0 只是目前沒有紀錄，不是預測。
-- ================================================================
WITH daily_counts AS (
    SELECT a.session_id, a.applied_at::date AS registration_date,
           COUNT(*) AS daily_count
    FROM public.exam_application AS a
    JOIN public.exam_session AS s ON s.session_id = a.session_id
    WHERE current_database() = 'teacher_selection_bench'
      AND a.applied_at BETWEEN s.registration_start_at AND s.registration_end_at
    GROUP BY a.session_id, a.applied_at::date
), calendar AS (
    SELECT s.session_id, s.session_name,
           d.day_at::date AS registration_date,
           COALESCE(dc.daily_count, 0) AS daily_count
    FROM public.exam_session AS s
    CROSS JOIN LATERAL generate_series(
        s.registration_start_at::date::timestamp,
        s.registration_end_at::date::timestamp,
        INTERVAL '1 day'
    ) AS d(day_at)
    LEFT JOIN daily_counts AS dc
        ON dc.session_id = s.session_id
       AND dc.registration_date = d.day_at::date
    WHERE current_database() = 'teacher_selection_bench'
), daily_stats AS (
    SELECT calendar.*,
           SUM(daily_count) OVER (PARTITION BY session_id) AS total_valid_count,
           SUM(daily_count) OVER (
               PARTITION BY session_id ORDER BY registration_date
               ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
           ) AS cumulative_count
    FROM calendar
)
SELECT session_id, session_name, registration_date, daily_count,
       total_valid_count,
       ROUND(100.0 * daily_count / NULLIF(total_valid_count, 0), 2) AS daily_pct,
       cumulative_count,
       ROUND(100.0 * cumulative_count / NULLIF(total_valid_count, 0), 2)
           AS cumulative_pct
FROM daily_stats
ORDER BY session_id, registration_date;

-- ================================================================
-- Query C：各場次單日報名尖峰（保留並列第一）
-- 無有效報名的場次沒有尖峰日期，不輸出虛構的尖峰。
-- ================================================================
WITH daily_counts AS (
    SELECT a.session_id, s.session_name,
           a.applied_at::date AS registration_date,
           COUNT(*) AS daily_count
    FROM public.exam_application AS a
    JOIN public.exam_session AS s ON s.session_id = a.session_id
    WHERE current_database() = 'teacher_selection_bench'
      AND a.applied_at BETWEEN s.registration_start_at AND s.registration_end_at
    GROUP BY a.session_id, s.session_name, a.applied_at::date
), ranked AS (
    SELECT daily_counts.*,
           DENSE_RANK() OVER (
               PARTITION BY session_id ORDER BY daily_count DESC
           ) AS daily_rank,
           SUM(daily_count) OVER (PARTITION BY session_id) AS total_valid_count
    FROM daily_counts
)
SELECT session_id, session_name, registration_date AS peak_date,
       daily_count AS peak_count, total_valid_count,
       ROUND(100.0 * daily_count / NULLIF(total_valid_count, 0), 2) AS peak_pct,
       daily_rank
FROM ranked
WHERE daily_rank = 1
ORDER BY session_id, peak_date;

-- ================================================================
-- Query D：時間邊界測試（VALUES 假設資料，不新增任何資料）
-- 固定長場次：9/20 09:00 至 9/30 17:00；短場次：9/29 09:00 起。
-- ================================================================
WITH test_cases(test_name, start_at, end_at, applied_at, expected) AS (
    VALUES
    ('報名開始前', TIMESTAMP '2026-09-20 09:00:00', TIMESTAMP '2026-09-30 17:00:00', TIMESTAMP '2026-09-20 08:59:59', 'before_start'),
    ('恰好開始', TIMESTAMP '2026-09-20 09:00:00', TIMESTAMP '2026-09-30 17:00:00', TIMESTAMP '2026-09-20 09:00:00', 'earlier'),
    ('72小時前一秒', TIMESTAMP '2026-09-20 09:00:00', TIMESTAMP '2026-09-30 17:00:00', TIMESTAMP '2026-09-27 16:59:59', 'earlier'),
    ('恰好72小時', TIMESTAMP '2026-09-20 09:00:00', TIMESTAMP '2026-09-30 17:00:00', TIMESTAMP '2026-09-27 17:00:00', 'last_72h'),
    ('72小時內', TIMESTAMP '2026-09-20 09:00:00', TIMESTAMP '2026-09-30 17:00:00', TIMESTAMP '2026-09-29 12:00:00', 'last_72h'),
    ('恰好截止', TIMESTAMP '2026-09-20 09:00:00', TIMESTAMP '2026-09-30 17:00:00', TIMESTAMP '2026-09-30 17:00:00', 'last_72h'),
    ('截止後一秒', TIMESTAMP '2026-09-20 09:00:00', TIMESTAMP '2026-09-30 17:00:00', TIMESTAMP '2026-09-30 17:00:01', 'after_deadline'),
    ('短場次開始前', TIMESTAMP '2026-09-29 09:00:00', TIMESTAMP '2026-09-30 17:00:00', TIMESTAMP '2026-09-29 08:59:59', 'before_start'),
    ('短場次恰好開始', TIMESTAMP '2026-09-29 09:00:00', TIMESTAMP '2026-09-30 17:00:00', TIMESTAMP '2026-09-29 09:00:00', 'last_72h')
), evaluated AS (
    SELECT test_cases.*,
           CASE
               WHEN applied_at < start_at THEN 'before_start'
               WHEN applied_at > end_at THEN 'after_deadline'
               WHEN applied_at >= GREATEST(start_at, end_at - INTERVAL '72 hours')
                   THEN 'last_72h'
               ELSE 'earlier'
           END AS actual
    FROM test_cases
)
SELECT test_name, start_at, end_at, applied_at, expected, actual,
       expected = actual AS test_passed
FROM evaluated;

-- ================================================================
-- 額外驗證：A 筆數、B 筆數、實際報名總數及期間內筆數
-- ================================================================
SELECT COUNT(*) AS expected_query_a_rows,
       COALESCE(SUM(registration_end_at::date - registration_start_at::date + 1), 0)
           AS expected_query_b_rows
FROM public.exam_session
WHERE current_database() = 'teacher_selection_bench';

SELECT COUNT(*) AS total_applications,
       COUNT(*) FILTER (WHERE a.applied_at BETWEEN s.registration_start_at
                                               AND s.registration_end_at) AS valid_applications
FROM public.exam_application AS a
JOIN public.exam_session AS s ON s.session_id = a.session_id
WHERE current_database() = 'teacher_selection_bench';
