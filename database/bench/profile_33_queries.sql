-- Optional one-pass screening of substantive 3.3 relational queries.
-- Uses the supplied SQL files; 02_A is the supplied prelim_threshold revision.
-- Not a rigorous ranking: one timed execution per query, fixed order, differing caches.
-- No VALUES tests or MongoDB. Does not change data or indexes.
BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL lock_timeout='5s';
SET LOCAL search_path=public,pg_catalog;
DO $screen$
DECLARE
    labels text[] := ARRAY['01','02_A','02_B','03_A','03_B','04_A','04_B','04_C'];
    qs text[] := ARRAY[
$q$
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
    q.subject_id
$q$,
$q$
SELECT
    q.session_id,
    s.session_name,
    q.subject_id,
    sub.subject_name,
    q.prelim_threshold,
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
         sub.subject_name, q.prelim_threshold
ORDER BY q.session_id, avg_score DESC NULLS LAST, q.subject_id
$q$,
$q$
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
ORDER BY session_id, subject_id, bucket_no
$q$,
$q$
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
ORDER BY s.require_teaching_cert DESC, s.require_cte DESC, s.require_bachelor DESC
$q$,
$q$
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
ORDER BY e.session_id, e.subject_id, e.application_id
$q$,
$q$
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
ORDER BY session_id
$q$,
$q$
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
ORDER BY session_id, registration_date
$q$,
$q$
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
ORDER BY session_id, peak_date
$q$];
    i integer;
    p jsonb;
    results jsonb := '[]'::jsonb;
    r jsonb;
BEGIN
    IF current_database()<>'teacher_selection_bench' OR current_setting('transaction_read_only')<>'on' THEN
        RAISE EXCEPTION 'Run entire file on teacher_selection_bench in a read-only transaction.';
    END IF;
    FOR i IN 1..array_length(qs,1) LOOP
        EXECUTE 'EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) '||qs[i] INTO p;
        p:=p->0;
        r:=jsonb_build_object('query',labels[i],'execution_ms',(p->>'Execution Time')::numeric,'actual_rows',(p->'Plan'->>'Actual Rows')::numeric);
        results:=results||jsonb_build_array(r);
        RAISE NOTICE 'SCREEN | %',r;
    END LOOP;
    SELECT jsonb_agg(x ORDER BY (x->>'execution_ms')::numeric DESC) INTO results FROM jsonb_array_elements(results) a(x);
    RAISE NOTICE 'SCREEN_RANKING: %',jsonb_pretty(results);
    RAISE NOTICE 'SCREEN_STATUS=SUCCESS';
END;
$screen$;
ROLLBACK;
