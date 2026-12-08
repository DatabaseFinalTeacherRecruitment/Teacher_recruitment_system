-- Experiment C: 3.3.3 Query A, EXISTS vs LEFT JOIN + GROUP BY.
-- Run entire file using psql -X -v ON_ERROR_STOP=1, only on teacher_selection_bench.
-- Read-only repeatable-read snapshot; no data, schema or index changes.
-- C1 is the original supplied 03_qualification_analysis.sql Query A.
-- C2 replaces only its historical CTE, preserving the aggregation and all rules.
-- UTF-8 file. ASCII log labels; Chinese literals must remain unchanged.
BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL lock_timeout = '5s';
SET LOCAL search_path = public, pg_catalog;
DO $experiment_c$
DECLARE
    q_exists CONSTANT text := $q1$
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
$q1$;
    q_join CONSTANT text := $q2$
WITH historical AS (
    SELECT
        a.application_id,
        a.session_id,
        a.subject_id,
        a.applied_at,
        s.require_teaching_cert,
        s.require_cte,
        s.require_bachelor,
        COUNT(t.teacher_cert_id) > 0 AS has_teaching_cert,
        COUNT(c.cte_id) > 0 AS has_cte,
        COUNT(e.edu_id) > 0 AS has_bachelor
    FROM public.exam_application AS a
    JOIN public.exam_session AS s ON s.session_id = a.session_id
    LEFT JOIN public.teacher_certificate AS t
        ON t.candidate_id = a.candidate_id
       AND t.subject_id = a.subject_id
       AND t.created_at <= a.applied_at
       AND (t.deleted_at IS NULL OR a.applied_at < t.deleted_at)
       AND t.issue_date <= a.applied_at::date
    LEFT JOIN public.candidate_cte AS c
        ON c.candidate_id = a.candidate_id
       AND c.created_at <= a.applied_at
       AND (c.deleted_at IS NULL OR a.applied_at < c.deleted_at)
    LEFT JOIN public.candidate_education AS e
        ON e.candidate_id = a.candidate_id
       AND e.created_at <= a.applied_at
       AND (e.deleted_at IS NULL OR a.applied_at < e.deleted_at)
       AND e.degree_level IN ('學士', '碩士', '博士')
       AND e.edu_status = '畢業'
       AND e.graduation_year_month <= to_char(a.applied_at, 'YYYYMM')
    WHERE current_database() = 'teacher_selection_bench'
    GROUP BY a.application_id, a.session_id, a.subject_id, a.applied_at,
             s.require_teaching_cert, s.require_cte, s.require_bachelor), evaluated AS (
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
$q2$;
    -- Per-application check uses the identical CTEs, not just group totals.
    detail_exists CONSTANT text := $d1$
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
SELECT application_id, session_id, subject_id, applied_at,
       require_teaching_cert, require_cte, require_bachelor,
       has_teaching_cert, has_cte, has_bachelor, is_eligible
FROM evaluated
$d1$;
    detail_join CONSTANT text := $d2$
WITH historical AS (
    SELECT
        a.application_id,
        a.session_id,
        a.subject_id,
        a.applied_at,
        s.require_teaching_cert,
        s.require_cte,
        s.require_bachelor,
        COUNT(t.teacher_cert_id) > 0 AS has_teaching_cert,
        COUNT(c.cte_id) > 0 AS has_cte,
        COUNT(e.edu_id) > 0 AS has_bachelor
    FROM public.exam_application AS a
    JOIN public.exam_session AS s ON s.session_id = a.session_id
    LEFT JOIN public.teacher_certificate AS t
        ON t.candidate_id = a.candidate_id
       AND t.subject_id = a.subject_id
       AND t.created_at <= a.applied_at
       AND (t.deleted_at IS NULL OR a.applied_at < t.deleted_at)
       AND t.issue_date <= a.applied_at::date
    LEFT JOIN public.candidate_cte AS c
        ON c.candidate_id = a.candidate_id
       AND c.created_at <= a.applied_at
       AND (c.deleted_at IS NULL OR a.applied_at < c.deleted_at)
    LEFT JOIN public.candidate_education AS e
        ON e.candidate_id = a.candidate_id
       AND e.created_at <= a.applied_at
       AND (e.deleted_at IS NULL OR a.applied_at < e.deleted_at)
       AND e.degree_level IN ('學士', '碩士', '博士')
       AND e.edu_status = '畢業'
       AND e.graduation_year_month <= to_char(a.applied_at, 'YYYYMM')
    WHERE current_database() = 'teacher_selection_bench'
    GROUP BY a.application_id, a.session_id, a.subject_id, a.applied_at,
             s.require_teaching_cert, s.require_cte, s.require_bachelor), evaluated AS (
    SELECT
        historical.*,
        (NOT require_teaching_cert OR has_teaching_cert)
        AND (NOT require_cte OR has_cte)
        AND (NOT require_bachelor OR has_bachelor) AS is_eligible
    FROM historical
)
SELECT application_id, session_id, subject_id, applied_at,
       require_teaching_cert, require_cte, require_bachelor,
       has_teaching_cert, has_cte, has_bachelor, is_eligible
FROM evaluated
$d2$;
    snapshot_sql CONSTANT text := $snap$
        SELECT coalesce(jsonb_agg(to_jsonb(x) ORDER BY x.index_oid),'[]'::jsonb)
        FROM (
            SELECT i.indexrelid::text AS index_oid, c.relname::text AS index_name,
                   i.indrelid::regclass::text AS table_name,
                   pg_get_indexdef(i.indexrelid) AS index_definition,
                   i.indisvalid, i.indisready, i.indislive, i.indisunique, i.indisprimary
            FROM pg_catalog.pg_index i
            JOIN pg_catalog.pg_class c ON c.oid=i.indexrelid
            WHERE i.indrelid IN ('public.exam_application'::regclass,
                'public.exam_session'::regclass, 'public.candidate_education'::regclass,
                'public.candidate_cte'::regclass, 'public.teacher_certificate'::regclass,
                'public.candidate_experience'::regclass)
        ) x
    $snap$;
    expected_names CONSTANT text[] := ARRAY['idx_education_history','idx_cte_history',
        'idx_certificate_history','idx_experience_history','idx_application_session_subject'];
    expected_tables CONSTANT text[] := ARRAY['candidate_education','candidate_cte',
        'teacher_certificate','candidate_experience','exam_application'];
    conditions CONSTANT text[] := ARRAY['C1_exists','C2_join_group'];
    before_indexes jsonb;
    after_indexes jsonb;
    check_ok boolean;
    expected_cols text[];
    counts jsonb;
    app_total bigint;
    app_synthetic bigint;
    q text;
    cond text;
    phase integer;
    run_no integer;
    k integer;
    plan_doc jsonb;
    root_plan jsonb;
    measurements jsonb := '[]'::jsonb;
    medians jsonb := '{}'::jsonb;
    median_doc jsonb;
    result_exists jsonb;
    result_join jsonb;
    detail_check jsonb;
    expected_groups bigint;
    t1 numeric;
    t2 numeric;
    diagnostic_state text;
    diagnostic_message text;
    diagnostic_context text;
BEGIN
    IF current_database() <> 'teacher_selection_bench' THEN
        RAISE EXCEPTION 'Wrong database: %. Only teacher_selection_bench is allowed.', current_database();
    END IF;
    IF current_setting('transaction_read_only') <> 'on' OR current_setting('transaction_isolation') <> 'repeatable read' THEN
        RAISE EXCEPTION 'Run the entire file in one psql session: read-only repeatable-read required.';
    END IF;
    -- Prevent conflicting DDL; ordinary reads/writes may continue, but use an idle bench for timing.
    LOCK TABLE public.exam_application, public.exam_session, public.candidate_education,
        public.candidate_cte, public.teacher_certificate, public.candidate_experience IN ACCESS SHARE MODE;
    FOR k IN 1..5 LOOP
        expected_cols := CASE WHEN k=5 THEN ARRAY['session_id','subject_id']
                         ELSE ARRAY['candidate_id','created_at','deleted_at'] END;
        SELECT i.indisvalid AND i.indisready AND i.indislive AND NOT i.indisunique
               AND NOT i.indisprimary AND NOT i.indisexclusion AND i.indpred IS NULL
               AND i.indexprs IS NULL AND i.indnatts=i.indnkeyatts AND am.amname='btree'
               AND ARRAY(SELECT pg_get_indexdef(i.indexrelid,g.n,true)
                         FROM generate_series(1,i.indnkeyatts::int) g(n) ORDER BY g.n)=expected_cols
          INTO check_ok
        FROM pg_catalog.pg_index i JOIN pg_catalog.pg_class c ON c.oid=i.indexrelid
        JOIN pg_catalog.pg_am am ON am.oid=c.relam
        WHERE i.indexrelid=to_regclass('public.'||expected_names[k])
          AND i.indrelid=to_regclass('public.'||expected_tables[k]);
        IF check_ok IS DISTINCT FROM true THEN
            RAISE EXCEPTION 'Missing or unexpected original index: %',expected_names[k];
        END IF;
    END LOOP;
    EXECUTE snapshot_sql INTO before_indexes;
    SELECT count(*),count(*) FILTER (WHERE candidate_id ~ '^X[0-9]{9}$'
           AND candidate_id COLLATE "C" BETWEEN 'X000000001' AND 'X000100000')
      INTO app_total,app_synthetic FROM public.exam_application;
    IF app_synthetic <> 600000 THEN
        RAISE EXCEPTION 'Expected 600000 synthetic applications, found %. Inspect data; do not regenerate automatically.',app_synthetic;
    END IF;
    SELECT jsonb_build_object('exam_application',app_total,'exam_session',(SELECT count(*) FROM public.exam_session),
         'candidate_education',(SELECT count(*) FROM public.candidate_education),
         'candidate_cte',(SELECT count(*) FROM public.candidate_cte),
         'teacher_certificate',(SELECT count(*) FROM public.teacher_certificate)) INTO counts;
    SELECT count(*) INTO expected_groups FROM (
        SELECT DISTINCT require_teaching_cert,require_cte,require_bachelor FROM public.exam_session
    ) g;
    RAISE NOTICE 'C | database=% | PostgreSQL=% | synthetic=% | table_counts=% | expected_groups=%',
        current_database(),current_setting('server_version'),app_synthetic,counts,expected_groups;
    RAISE NOTICE 'C | settings | isolation=% | read_only=% | work_mem=% | jit=% | max_parallel_workers_per_gather=% | enable_seqscan=% | enable_indexscan=% | enable_bitmapscan=% | enable_hashjoin=% | enable_mergejoin=% | enable_nestloop=%',
        current_setting('transaction_isolation'),current_setting('transaction_read_only'),current_setting('work_mem'),
        current_setting('jit'),current_setting('max_parallel_workers_per_gather'),current_setting('enable_seqscan'),
        current_setting('enable_indexscan'),current_setting('enable_bitmapscan'),current_setting('enable_hashjoin'),
        current_setting('enable_mergejoin'),current_setting('enable_nestloop');
    RAISE NOTICE 'BEFORE_INDEXES: %',jsonb_pretty(before_indexes);
    FOR phase IN 1..2 LOOP
        cond := conditions[phase];
        q := CASE WHEN phase=1 THEN q_exists ELSE q_join END;
        FOR run_no IN 0..3 LOOP
            EXECUTE 'EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) '||q INTO plan_doc;
            plan_doc := plan_doc->0;
            root_plan := plan_doc->'Plan';
            IF plan_doc->>'Execution Time' IS NULL OR (root_plan->>'Actual Rows')::numeric IS DISTINCT FROM expected_groups::numeric THEN
                RAISE EXCEPTION 'Unexpected plan/output rows in % run %',cond,run_no;
            END IF;
            RAISE NOTICE 'C | % | run=% | execution_ms=% | planning_ms=% | actual_rows=% | shared_hit=% | shared_read=% | temp_read=% | temp_written=% | root_node=%',
                cond,CASE WHEN run_no=0 THEN 'warmup' ELSE run_no::text END,
                plan_doc->>'Execution Time',plan_doc->>'Planning Time',root_plan->>'Actual Rows',
                coalesce(root_plan->>'Shared Hit Blocks','0'),coalesce(root_plan->>'Shared Read Blocks','0'),
                coalesce(root_plan->>'Temp Read Blocks','0'),coalesce(root_plan->>'Temp Written Blocks','0'),root_plan->>'Node Type';
            measurements := measurements || jsonb_build_array(jsonb_build_object(
                'condition',cond,'run',run_no,'warmup',run_no=0,
                'execution_ms',(plan_doc->>'Execution Time')::numeric,
                'planning_ms',(plan_doc->>'Planning Time')::numeric,
                'actual_rows',(root_plan->>'Actual Rows')::numeric,
                'shared_hit',coalesce((root_plan->>'Shared Hit Blocks')::numeric,0),
                'shared_read',coalesce((root_plan->>'Shared Read Blocks')::numeric,0),
                'temp_read',coalesce((root_plan->>'Temp Read Blocks')::numeric,0),
                'temp_written',coalesce((root_plan->>'Temp Written Blocks')::numeric,0),
                'explain',plan_doc));
        END LOOP;
        SELECT m INTO median_doc FROM jsonb_array_elements(measurements) AS a(m)
        WHERE m->>'condition'=cond AND (m->>'run')::int>0
        ORDER BY (m->>'execution_ms')::numeric,(m->>'run')::int OFFSET 1 LIMIT 1;
        medians := medians || jsonb_build_object(cond,median_doc);
    END LOOP;
    -- Compare full summary rows (all output fields including NULL and all zero-app groups).
    EXECUTE 'SELECT coalesce(jsonb_agg(to_jsonb(q) ORDER BY require_teaching_cert DESC,require_cte DESC,require_bachelor DESC),''[]''::jsonb) FROM ('||q_exists||') q' INTO result_exists;
    EXECUTE 'SELECT coalesce(jsonb_agg(to_jsonb(q) ORDER BY require_teaching_cert DESC,require_cte DESC,require_bachelor DESC),''[]''::jsonb) FROM ('||q_join||') q' INTO result_join;
    IF result_exists IS DISTINCT FROM result_join THEN
        RAISE EXCEPTION 'Summary result mismatch.';
    END IF;
    IF (SELECT sum((r->>'application_count')::bigint) FROM jsonb_array_elements(result_exists) x(r)) IS DISTINCT FROM app_total::numeric THEN
        RAISE EXCEPTION 'Summary application count mismatch.';
    END IF;
    -- Compare every application and every flag, preserving multiplicity. Not timed.
    EXECUTE 'WITH c1 AS MATERIALIZED ('||detail_exists||'), c2 AS MATERIALIZED ('||detail_join||') '
          || $verify$SELECT jsonb_build_object('c1_rows',(SELECT count(*) FROM c1),
             'c2_rows',(SELECT count(*) FROM c2),
             'c1_distinct_applications',(SELECT count(DISTINCT application_id) FROM c1),
             'c2_distinct_applications',(SELECT count(DISTINCT application_id) FROM c2),
             'c1_minus_c2',(SELECT count(*) FROM (SELECT * FROM c1 EXCEPT ALL SELECT * FROM c2) d),
             'c2_minus_c1',(SELECT count(*) FROM (SELECT * FROM c2 EXCEPT ALL SELECT * FROM c1) d))$verify$
          INTO detail_check;
    IF (detail_check->>'c1_rows')::bigint IS DISTINCT FROM app_total
       OR (detail_check->>'c2_rows')::bigint IS DISTINCT FROM app_total
       OR (detail_check->>'c1_distinct_applications')::bigint IS DISTINCT FROM app_total
       OR (detail_check->>'c2_distinct_applications')::bigint IS DISTINCT FROM app_total
       OR (detail_check->>'c1_minus_c2')::bigint IS DISTINCT FROM 0::bigint
       OR (detail_check->>'c2_minus_c1')::bigint IS DISTINCT FROM 0::bigint THEN
        RAISE EXCEPTION 'Per-application result mismatch: %',detail_check;
    END IF;
    EXECUTE snapshot_sql INTO after_indexes;
    IF before_indexes IS DISTINCT FROM after_indexes THEN
        RAISE EXCEPTION 'Index metadata mismatch.';
    END IF;
    RAISE NOTICE '========== C: SUMMARY ==========';
    RAISE NOTICE 'RESULT_EQUAL=true | summary_rows=% | application_rows=% | all_index_metadata_equal=true',jsonb_array_length(result_exists),app_total;
    RAISE NOTICE 'DETAIL_CHECK: %',detail_check;
    RAISE NOTICE 'QUALIFICATION_SUMMARY: %',jsonb_pretty(result_exists);
    FOR phase IN 1..2 LOOP
        cond := conditions[phase];
        median_doc := medians->cond;
        RAISE NOTICE 'MEDIAN | % | %',cond,median_doc-'explain';
        RAISE NOTICE 'MEDIAN_PLAN | % | %',cond,jsonb_pretty(median_doc->'explain');
    END LOOP;
    t1 := (medians->'C1_exists'->>'execution_ms')::numeric;
    t2 := (medians->'C2_join_group'->>'execution_ms')::numeric;
    RAISE NOTICE 'SPEEDUP C1/C2=% | time_reduction_pct=%',round(t1/nullif(t2,0),3),round(100*(1-t2/nullif(t1,0)),3);
    RAISE NOTICE 'ALL_MEASUREMENTS_JSON: %',jsonb_pretty(measurements);
    RAISE NOTICE 'FINAL_INDEX_CHECK: %',jsonb_pretty(after_indexes);
    RAISE NOTICE 'C_STATUS=SUCCESS';
EXCEPTION WHEN OTHERS THEN
    GET STACKED DIAGNOSTICS diagnostic_state=RETURNED_SQLSTATE,diagnostic_message=MESSAGE_TEXT,diagnostic_context=PG_EXCEPTION_CONTEXT;
    RAISE WARNING 'C_STATUS=FAILED | SQLSTATE=% | MESSAGE=% | CONTEXT=%',diagnostic_state,diagnostic_message,diagnostic_context;
    RAISE;
END;
$experiment_c$;
ROLLBACK;
