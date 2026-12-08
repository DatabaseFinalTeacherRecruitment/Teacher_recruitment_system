-- 3.4 Experiment B: application list, session 11003 / subject EN.
-- Run the WHOLE file on teacher_selection_bench only, in an autocommit session.
-- B0 = no dedicated list index, NOT no indexes at all (constraints remain).
-- B1 = original two-column index; B2 = temporary three-column index instead.
-- Physical index DDL is confined to a subtransaction that ALWAYS rolls back.
-- No INSERT/UPDATE/DELETE/ANALYZE, no changes to schema.sql or extras.sql.
-- Use only results ending in B_STATUS=SUCCESS. ASCII notices avoid mojibake.
DO $experiment_b$
DECLARE
    query_sql CONSTANT text := $query$
        SELECT a.application_id, a.candidate_id, a.applied_at, a.is_paid, a.ticket_number
        FROM public.exam_application a
        WHERE a.session_id = '11003' AND a.subject_id = 'EN'
        ORDER BY a.applied_at
    $query$;
    -- Canonical order only for equality checking, NOT the measured query.
    result_sql CONSTANT text :=
        'SELECT coalesce(jsonb_agg(to_jsonb(q) ORDER BY q.applied_at,q.application_id), ''[]''::jsonb) FROM ('
        || query_sql || ') q';
    expected_names CONSTANT text[] := ARRAY['idx_education_history','idx_cte_history',
        'idx_certificate_history','idx_experience_history','idx_application_session_subject'];
    expected_tables CONSTANT text[] := ARRAY['candidate_education','candidate_cte',
        'teacher_certificate','candidate_experience','exam_application'];
    snapshot_sql CONSTANT text := $snapshot$
        SELECT coalesce(jsonb_agg(to_jsonb(s) ORDER BY s.index_oid),'[]'::jsonb)
        FROM (
            SELECT i.indexrelid::text AS index_oid, c.relname::text AS index_name,
                   pg_get_indexdef(i.indexrelid) AS index_definition,
                   i.indisvalid, i.indisready, i.indislive, i.indisunique, i.indisprimary,
                   i.indrelid::text AS table_oid
            FROM pg_catalog.pg_index i JOIN pg_catalog.pg_class c ON c.oid=i.indexrelid
            WHERE i.indrelid='public.exam_application'::regclass
               OR i.indexrelid IN (to_regclass('public.idx_education_history'),
                  to_regclass('public.idx_cte_history'),to_regclass('public.idx_certificate_history'),
                  to_regclass('public.idx_experience_history'))
        ) s
    $snapshot$;
    phases CONSTANT text[] := ARRAY['B1_original','B0_no_dedicated','B2_ordered'];
    original_oid oid;
    original_definition text;
    original_bytes bigint;
    proposed_bytes bigint;
    proposed_build_start timestamptz;
    proposed_build_ms numeric;
    before_indexes jsonb;
    after_indexes jsonb;
    final_checks jsonb := '[]'::jsonb;
    check_row jsonb;
    check_ok boolean;
    expected_cols text[];
    table_rows bigint;
    benchmark_rows bigint;
    target_rows bigint;
    distinct_times bigint;
    phase integer;
    run_no integer;
    k integer;
    condition_name text;
    plan_doc jsonb;
    root_plan jsonb;
    current_result jsonb;
    reference_result jsonb;
    measurements jsonb := '[]'::jsonb;
    medians jsonb := '{}'::jsonb;
    median_doc jsonb;
    t0 numeric;
    t1 numeric;
    t2 numeric;
    diagnostic_state text;
    diagnostic_message text;
    diagnostic_detail text;
    diagnostic_hint text;
    diagnostic_context text;
BEGIN
    IF current_database() <> 'teacher_selection_bench' THEN
        RAISE EXCEPTION 'Wrong database: %. Only teacher_selection_bench is allowed.',current_database();
    END IF;
    PERFORM set_config('lock_timeout','5s',true);
    LOCK TABLE public.exam_application IN ACCESS EXCLUSIVE MODE;
    -- Protect other named indexes from concurrent DDL; no changes to these tables.
    LOCK TABLE public.candidate_education,public.candidate_cte,public.teacher_certificate,
               public.candidate_experience IN ACCESS SHARE MODE;

    IF to_regclass('public.idx_bench_application_session_subject_applied_at') IS NOT NULL THEN
        RAISE EXCEPTION 'Proposed index name already exists. Stop; do not drop it automatically.';
    END IF;
    -- Verify all five known indexes before any DDL. Only nonconstraint original can be dropped.
    FOR k IN 1..5 LOOP
        expected_cols := CASE WHEN k=5 THEN ARRAY['session_id','subject_id']
                              ELSE ARRAY['candidate_id','created_at','deleted_at'] END;
        SELECT coalesce(i.indisvalid AND i.indisready AND i.indislive
               AND NOT i.indisunique AND NOT i.indisprimary AND NOT i.indisexclusion
               AND i.indpred IS NULL AND i.indexprs IS NULL AND i.indnatts=i.indnkeyatts
               AND am.amname='btree'
               AND ARRAY(SELECT pg_get_indexdef(i.indexrelid,g.n,true)
                         FROM generate_series(1,i.indnkeyatts::int) g(n) ORDER BY g.n)=expected_cols
               AND NOT EXISTS (SELECT 1 FROM pg_catalog.pg_constraint pc WHERE pc.conindid=i.indexrelid),false)
          INTO check_ok
        FROM pg_catalog.pg_index i JOIN pg_catalog.pg_class c ON c.oid=i.indexrelid
        JOIN pg_catalog.pg_am am ON am.oid=c.relam
        WHERE i.indexrelid=to_regclass('public.'||expected_names[k])
          AND i.indrelid=to_regclass('public.'||expected_tables[k]);
        IF check_ok IS DISTINCT FROM true THEN
            RAISE EXCEPTION 'Missing or unexpected original index: %',expected_names[k];
        END IF;
    END LOOP;
    original_oid := to_regclass('public.idx_application_session_subject')::oid;
    original_definition := pg_get_indexdef(original_oid);
    original_bytes := pg_relation_size(original_oid::regclass);
    EXECUTE snapshot_sql INTO before_indexes;

    SELECT count(*),count(*) FILTER (WHERE candidate_id ~ '^X[0-9]{9}$'
               AND candidate_id COLLATE "C" BETWEEN 'X000000001' AND 'X000100000'),
           count(*) FILTER (WHERE session_id='11003' AND subject_id='EN'),
           count(DISTINCT applied_at) FILTER (WHERE session_id='11003' AND subject_id='EN')
      INTO table_rows,benchmark_rows,target_rows,distinct_times
    FROM public.exam_application;
    IF benchmark_rows<>600000 OR target_rows=0 THEN
        RAISE EXCEPTION 'Data check failed: synthetic=% (expected 600000), target=% (must be positive). Check validate_bench_data_v2.sql; do not regenerate automatically.',benchmark_rows,target_rows;
    END IF;
    RAISE NOTICE 'B | database=% | PostgreSQL=% | application_total=% | synthetic=% | target_rows=% | distinct_applied_at=%',
       current_database(),current_setting('server_version'),table_rows,benchmark_rows,target_rows,distinct_times;
    RAISE NOTICE 'B | original_oid=% | original_definition=% | original_index_bytes=%',original_oid,original_definition,original_bytes;
    RAISE NOTICE 'B | settings: enable_seqscan=% enable_indexscan=% enable_indexonlyscan=% enable_bitmapscan=% enable_sort=% max_parallel_workers_per_gather=% work_mem=% jit=%',
        current_setting('enable_seqscan'),current_setting('enable_indexscan'),current_setting('enable_indexonlyscan'),
        current_setting('enable_bitmapscan'),current_setting('enable_sort'),current_setting('max_parallel_workers_per_gather'),current_setting('work_mem'),current_setting('jit');
    RAISE NOTICE 'BEFORE_INDEXES: %',jsonb_pretty(before_indexes);

    -- PL/pgSQL EXCEPTION block = subtransaction. Roll back even on successful measurement.
    BEGIN
        FOR phase IN 1..3 LOOP
            condition_name := phases[phase];
            IF phase=2 THEN
                DROP INDEX public.idx_application_session_subject;
                IF to_regclass('public.idx_application_session_subject') IS NOT NULL THEN
                    RAISE EXCEPTION 'Original index still exists in B0';
                END IF;
            ELSIF phase=3 THEN
                proposed_build_start := clock_timestamp();
                CREATE INDEX idx_bench_application_session_subject_applied_at
                    ON public.exam_application USING btree(session_id,subject_id,applied_at);
                proposed_build_ms := extract(epoch FROM clock_timestamp()-proposed_build_start)*1000;
                proposed_bytes := pg_relation_size('public.idx_bench_application_session_subject_applied_at'::regclass);
                RAISE NOTICE 'B | proposed_index_bytes=% | proposed_build_ms=% (excluded from query measurements)',proposed_bytes,round(proposed_build_ms,3);
            END IF;
            -- Report all available indexes, including constraint indexes in every phase.
            EXECUTE snapshot_sql INTO check_row;
            RAISE NOTICE 'PHASE_INDEXES | % | %',condition_name,check_row;
            FOR run_no IN 0..3 LOOP
                EXECUTE 'EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) '||query_sql INTO plan_doc;
                plan_doc := plan_doc->0;
                root_plan := plan_doc->'Plan';
                IF plan_doc->>'Execution Time' IS NULL OR root_plan->>'Actual Rows' IS NULL
                   OR (root_plan->>'Actual Rows')::numeric IS DISTINCT FROM target_rows::numeric THEN
                    RAISE EXCEPTION 'Unexpected EXPLAIN result in % run %',condition_name,run_no;
                END IF;
                RAISE NOTICE 'B | % | run=% | execution_ms=% | planning_ms=% | actual_rows=% | shared_hit=% | shared_read=% | root_node=%',
                    condition_name,CASE WHEN run_no=0 THEN 'warmup' ELSE run_no::text END,
                    plan_doc->>'Execution Time',plan_doc->>'Planning Time',root_plan->>'Actual Rows',
                    coalesce(root_plan->>'Shared Hit Blocks','0'),coalesce(root_plan->>'Shared Read Blocks','0'),root_plan->>'Node Type';
                -- Keep all numeric EXPLAIN fields as numeric; PostgreSQL 18 returns e.g. 2.00.
                measurements := measurements || jsonb_build_array(jsonb_build_object(
                    'condition',condition_name,'run',run_no,'warmup',run_no=0,
                    'execution_ms',(plan_doc->>'Execution Time')::numeric,
                    'planning_ms',(plan_doc->>'Planning Time')::numeric,
                    'actual_rows',(root_plan->>'Actual Rows')::numeric,
                    'shared_hit',coalesce((root_plan->>'Shared Hit Blocks')::numeric,0),
                    'shared_read',coalesce((root_plan->>'Shared Read Blocks')::numeric,0),
                    'explain',plan_doc));
            END LOOP;
            EXECUTE result_sql INTO current_result;
            IF jsonb_array_length(current_result)<>target_rows THEN
                RAISE EXCEPTION 'Result count mismatch in %',condition_name;
            END IF;
            IF phase=1 THEN reference_result := current_result;
            ELSIF current_result IS DISTINCT FROM reference_result THEN
                RAISE EXCEPTION 'Full result mismatch in %',condition_name;
            END IF;
            RAISE NOTICE 'RESULT_CHECK | % | rows=% | equal_to_B1=true',condition_name,target_rows;
        END LOOP;
        RAISE EXCEPTION USING ERRCODE='ZB001',MESSAGE='intentional rollback of experiment B index changes';
    EXCEPTION WHEN SQLSTATE 'ZB001' THEN
        NULL;
    END;

    EXECUTE snapshot_sql INTO after_indexes;
    IF after_indexes IS DISTINCT FROM before_indexes
       OR to_regclass('public.idx_application_session_subject')::oid IS DISTINCT FROM original_oid
       OR pg_get_indexdef(original_oid) IS DISTINCT FROM original_definition
       OR to_regclass('public.idx_bench_application_session_subject_applied_at') IS NOT NULL THEN
        RAISE EXCEPTION 'Index restoration failed';
    END IF;
    FOR k IN 1..5 LOOP
        SELECT v INTO STRICT check_row FROM jsonb_array_elements(after_indexes) t(v)
        WHERE v->>'index_name'=expected_names[k];
        final_checks := final_checks || jsonb_build_array(check_row||jsonb_build_object('passed',true));
    END LOOP;
    IF jsonb_array_length(measurements)<>12 THEN RAISE EXCEPTION 'Incomplete measurement set'; END IF;
    FOR phase IN 1..3 LOOP
        SELECT m INTO STRICT median_doc FROM jsonb_array_elements(measurements) t(m)
        WHERE m->>'condition'=phases[phase] AND (m->>'run')::int>0
        ORDER BY (m->>'execution_ms')::numeric,(m->>'run')::int OFFSET 1 LIMIT 1;
        medians := medians||jsonb_build_object(phases[phase],median_doc);
    END LOOP;
    t0 := (medians->'B0_no_dedicated'->>'execution_ms')::numeric;
    t1 := (medians->'B1_original'->>'execution_ms')::numeric;
    t2 := (medians->'B2_ordered'->>'execution_ms')::numeric;
    RAISE NOTICE '========== B: SUMMARY ==========';
    RAISE NOTICE 'RESULT_EQUAL=true | rows=% | distinct_applied_at=% | restored_same_index_oid=true | restored_oid=% | all_index_metadata_equal=true | proposed_index_absent=true',target_rows,distinct_times,original_oid;
    FOR phase IN 1..3 LOOP
        median_doc := medians->(phases[phase]);
        RAISE NOTICE 'MEDIAN | % | %',phases[phase],median_doc-'explain';
    END LOOP;
    RAISE NOTICE 'SPEEDUP B0/B1=% | time_reduction_pct=%',round(t0/nullif(t1,0),3),round(100*(t0-t1)/nullif(t0,0),3);
    RAISE NOTICE 'SPEEDUP B0/B2=% | time_reduction_pct=%',round(t0/nullif(t2,0),3),round(100*(t0-t2)/nullif(t0,0),3);
    RAISE NOTICE 'SPEEDUP B1/B2=% | time_reduction_pct=%',round(t1/nullif(t2,0),3),round(100*(t1-t2)/nullif(t1,0),3);
    RAISE NOTICE 'INDEX_SIZE | original_bytes=% | proposed_bytes=% | proposed_build_ms=%',original_bytes,proposed_bytes,round(proposed_build_ms,3);
    FOR phase IN 1..3 LOOP
        RAISE NOTICE 'MEDIAN_PLAN | % | %',phases[phase],jsonb_pretty(medians->(phases[phase])->'explain');
    END LOOP;
    RAISE NOTICE 'ALL_MEASUREMENTS_JSON: %',jsonb_pretty(measurements);
    RAISE NOTICE 'FINAL_INDEX_CHECK: %',jsonb_pretty(final_checks);
    RAISE NOTICE 'B_STATUS=SUCCESS';
EXCEPTION WHEN OTHERS THEN
    -- Outer exception rolls back all DDL in this DO before emitting diagnostics.
    GET STACKED DIAGNOSTICS diagnostic_state=RETURNED_SQLSTATE,
        diagnostic_message=MESSAGE_TEXT, diagnostic_detail=PG_EXCEPTION_DETAIL,
        diagnostic_hint=PG_EXCEPTION_HINT, diagnostic_context=PG_EXCEPTION_CONTEXT;
    RAISE WARNING 'B_STATUS=FAILED | SQLSTATE=% | MESSAGE=%',diagnostic_state,diagnostic_message;
    RAISE WARNING 'DETAIL=% | HINT=% | CONTEXT=%',diagnostic_detail,diagnostic_hint,diagnostic_context;
END;
$experiment_b$;
