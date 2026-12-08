-- 修正合成資料識別：原有展示資料也可能為 X 開頭，只辨識實際生成的 ID 範圍。
-- 3.4 實驗 A：VS Code 診斷版 v3（替代原 benchmark_A_education_history.sql）
-- 僅在 teacher_selection_bench 執行；整份為單一 DO 敘述，不含外部 BEGIN/ROLLBACK。
-- 仍要求 250000 筆合成學歷及指定歷史樣本，不放寬原本的安全檢查。
-- 內層 EXCEPTION 回滾 DROP INDEX；外層 EXCEPTION 捕捉一般錯誤、回滾並顯示原始 SQLSTATE。
-- 只在 A_STATUS=SUCCESS 且 FINAL_INDEX_CHECK 五項 passed 為 true 時採用測量結果。
-- A_STATUS=FAILED 時不可將先前輸出的測量當成完成；保留 MESSAGE / SQLSTATE / CONTEXT。
-- 不要單獨執行 DROP INDEX，不修改原有資料列、Schema 或其他索引。
-- 若原連線已 aborted，先獨立執行 ROLLBACK; 再執行本檔。

DO $experiment_a$
DECLARE
    query_sql CONSTANT text := $query$
        SELECT *
        FROM public.candidate_education
        WHERE candidate_id = 'X000012345'
          AND created_at <= TIMESTAMP '2021-05-10 10:00:00'
          AND (deleted_at IS NULL OR TIMESTAMP '2021-05-10 10:00:00' < deleted_at)
        ORDER BY created_at, edu_id
    $query$;
    expected_columns CONSTANT text[] := ARRAY['candidate_id','created_at','deleted_at'];
    original_oid oid;
    original_definition text;
    original_valid boolean;
    table_rows bigint;
    benchmark_rows bigint;
    phase integer;
    run_no integer;
    condition_name text;
    plan_doc jsonb;
    root_plan jsonb;
    current_result jsonb;
    with_result jsonb;
    without_result jsonb;
    measurements jsonb := '[]'::jsonb;
    with_median jsonb;
    without_median jsonb;
    with_ms numeric;
    without_ms numeric;
    speedup numeric;
    diagnostic_state text;
    diagnostic_message text;
    diagnostic_detail text;
    diagnostic_hint text;
    diagnostic_context text;
    final_indexes jsonb;
BEGIN
    -- 必須在任何 DDL 之前檢查。使用獨立 bench，不靠 Git 分支隔離 DB。
    IF current_database() <> 'teacher_selection_bench' THEN
        RAISE EXCEPTION '拒絕執行：目前資料庫為 %，只允許 teacher_selection_bench', current_database();
    END IF;
    -- 兩組使用相同鎖及相同 planner 設定；避免其他連線同時讀寫或修改該表。
    -- 僅為本交易設定，回滾即恢復；若 5 秒無法取鎖就停止，不長時間等待。
    PERFORM set_config('lock_timeout','5s',true);
    LOCK TABLE public.candidate_education IN ACCESS EXCLUSIVE MODE;

    SELECT i.indexrelid, pg_get_indexdef(i.indexrelid),
           i.indisvalid AND i.indisready AND i.indislive
           AND NOT i.indisunique AND NOT i.indisprimary
           AND i.indpred IS NULL AND i.indexprs IS NULL
           AND i.indnkeyatts=3 AND i.indnatts=3
           AND am.amname='btree'
           AND ARRAY(SELECT pg_get_indexdef(i.indexrelid,k,true)
                     FROM generate_series(1, i.indnkeyatts::int) AS g(k) ORDER BY k)=expected_columns
      INTO original_oid, original_definition, original_valid
    FROM pg_catalog.pg_index i
    JOIN pg_catalog.pg_class c ON c.oid=i.indexrelid
    JOIN pg_catalog.pg_am am ON am.oid=c.relam
    WHERE i.indexrelid=to_regclass('public.idx_education_history')
      AND i.indrelid='public.candidate_education'::regclass;
    IF original_oid IS NULL OR original_valid IS DISTINCT FROM true THEN
        RAISE EXCEPTION '原始索引不存在、無效或定義不符；停止實驗，不自動修改索引。';
    END IF;

    SELECT count(*), count(*) FILTER (WHERE (candidate_id ~ '^X[0-9]{9}$' AND candidate_id COLLATE "C" BETWEEN 'X000000001' AND 'X000100000'))
      INTO table_rows, benchmark_rows FROM public.candidate_education;
    IF benchmark_rows <> 250000 THEN
        RAISE EXCEPTION '合成學歷預期 250000 筆，實際 %；先執行 validate_bench_data_v2.sql',benchmark_rows;
    END IF;
    RAISE NOTICE 'A | database=% | PostgreSQL=% | education_total=% | synthetic=%',
        current_database(),current_setting('server_version'),table_rows,benchmark_rows;
    RAISE NOTICE 'A | index_oid=% | index_definition=%',original_oid,original_definition;
    RAISE NOTICE 'A | settings: enable_seqscan=% enable_indexscan=% enable_bitmapscan=% max_parallel_workers_per_gather=% work_mem=% jit=%',
        current_setting('enable_seqscan'),current_setting('enable_indexscan'),current_setting('enable_bitmapscan'),
        current_setting('max_parallel_workers_per_gather'),current_setting('work_mem'),current_setting('jit');

    -- EXCEPTION 區塊是 PL/pgSQL 子交易。只在此區塊暫時刪除目標索引。
    -- 區塊末尾刻意拋出專用 SQLSTATE，使 DROP INDEX 回滾；PL/pgSQL 變數保留。
    -- 其他任何錯誤均不捕捉，讓外層交易中止。即使只執行整個 DO，也不會提交 DROP。
    BEGIN
        FOR phase IN 1..2 LOOP
            IF phase=1 THEN
                condition_name := 'with_index';
            ELSE
                condition_name := 'without_index';
                DROP INDEX public.idx_education_history;
                IF to_regclass('public.idx_education_history') IS NOT NULL THEN
                    RAISE EXCEPTION '目標索引未成功暫時移除';
                END IF;
            END IF;
            -- 同一個 SQL 字串及同一個 EXPLAIN 選項；第 0 次是暖機，不列入中位數。
            FOR run_no IN 0..3 LOOP
                EXECUTE 'EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) ' || query_sql INTO plan_doc;
                plan_doc := plan_doc->0;
                root_plan := plan_doc->'Plan';
                IF plan_doc->>'Execution Time' IS NULL THEN
                    RAISE EXCEPTION 'EXPLAIN 缺少 Execution Time';
                END IF;
                RAISE NOTICE 'A | % | run=% | execution_ms=% | planning_ms=% | actual_rows=% | shared_hit=% | shared_read=% | root_node=%',
                    condition_name,CASE WHEN run_no=0 THEN 'warmup' ELSE run_no::text END,
                    plan_doc->>'Execution Time',plan_doc->>'Planning Time',root_plan->>'Actual Rows',
                    coalesce(root_plan->>'Shared Hit Blocks','0'),coalesce(root_plan->>'Shared Read Blocks','0'),root_plan->>'Node Type';
                IF run_no>0 THEN
                    measurements := measurements || jsonb_build_array(jsonb_build_object(
                        'condition',condition_name,'run',run_no,
                        'execution_ms',(plan_doc->>'Execution Time')::numeric,
                        'planning_ms',(plan_doc->>'Planning Time')::numeric,
                        'shared_hit',coalesce((root_plan->>'Shared Hit Blocks')::bigint,0),
                        'shared_read',coalesce((root_plan->>'Shared Read Blocks')::bigint,0),
                        'actual_rows',(root_plan->>'Actual Rows')::numeric,
                        'explain',plan_doc));
                END IF;
            END LOOP;
            -- 不把結果一致性檢查的耗時納入測量。以完整、有序列資料比對，而非只比筆數。
            EXECUTE 'SELECT coalesce(jsonb_agg(to_jsonb(q) ORDER BY q.created_at,q.edu_id), ''[]''::jsonb) FROM (' || query_sql || ') q'
                INTO current_result;
            IF phase=1 THEN
                with_result := current_result;
                IF jsonb_array_length(with_result)<>2 OR NOT EXISTS (
                    SELECT 1 FROM jsonb_array_elements(with_result) AS r(row_data)
                    WHERE row_data->>'degree_level'='學士' AND row_data->>'deleted_at' IS NOT NULL
                ) THEN
                    RAISE EXCEPTION '歷史樣本不符預期：應為兩筆且包含已軟刪除的舊學士；請先驗證 D1。';
                END IF;
            ELSE
                without_result := current_result;
            END IF;
        END LOOP;
        IF with_result IS DISTINCT FROM without_result THEN
            RAISE EXCEPTION '有無索引查詢結果不同，不能進行效能比較';
        END IF;
        -- 刻意回滾子交易內的 DROP INDEX，絕非用 CREATE INDEX 重建。
        RAISE EXCEPTION USING ERRCODE='ZA001', MESSAGE='rollback temporary index removal';
    EXCEPTION WHEN SQLSTATE 'ZA001' THEN
        NULL;
    END;

    IF to_regclass('public.idx_education_history')::oid IS DISTINCT FROM original_oid
       OR pg_get_indexdef(original_oid) IS DISTINCT FROM original_definition
       OR NOT EXISTS (SELECT 1 FROM pg_catalog.pg_index WHERE indexrelid=original_oid AND indisvalid AND indisready AND indislive) THEN
        RAISE EXCEPTION '索引還原驗證失敗，停止並回滾外層交易';
    END IF;
    IF jsonb_array_length(measurements)<>6 OR with_result IS DISTINCT FROM without_result THEN
        RAISE EXCEPTION '測量或一致性驗證不完整';
    END IF;

    -- 依 Execution Time 排序取中間一筆；同時保留該次的 plan 和 buffer 數量。
    SELECT m INTO STRICT with_median FROM jsonb_array_elements(measurements) AS t(m)
    WHERE m->>'condition'='with_index' ORDER BY (m->>'execution_ms')::numeric,(m->>'run')::int OFFSET 1 LIMIT 1;
    SELECT m INTO STRICT without_median FROM jsonb_array_elements(measurements) AS t(m)
    WHERE m->>'condition'='without_index' ORDER BY (m->>'execution_ms')::numeric,(m->>'run')::int OFFSET 1 LIMIT 1;
    with_ms := (with_median->>'execution_ms')::numeric;
    without_ms := (without_median->>'execution_ms')::numeric;
    speedup := round(without_ms / nullif(with_ms,0),3);

    RAISE NOTICE '========== A: SUMMARY ==========';
    RAISE NOTICE 'RESULT_EQUAL=true | rows=% | restored_same_index_oid=true | restored_oid=%',jsonb_array_length(with_result),original_oid;
    RAISE NOTICE 'HISTORICAL_ROWS: %',jsonb_pretty(with_result);
    RAISE NOTICE 'WITH_INDEX_MEDIAN | %',with_median-'explain';
    RAISE NOTICE 'WITHOUT_INDEX_MEDIAN | %',without_median-'explain';
    RAISE NOTICE 'SPEEDUP (without / with)=% | time_reduction_pct=%',speedup,round(100*(without_ms-with_ms)/nullif(without_ms,0),3);
    RAISE NOTICE 'WITH_INDEX_MEDIAN_PLAN (full JSON): %',jsonb_pretty(with_median->'explain');
    RAISE NOTICE 'WITHOUT_INDEX_MEDIAN_PLAN (full JSON): %',jsonb_pretty(without_median->'explain');
    -- 額外保存全部正式測量的完整計畫，便於重現與比較。
    RAISE NOTICE 'ALL_MEASUREMENTS_JSON: %',jsonb_pretty(measurements);
    -- 仍在同一個 DO 內驗證五個索引；不另開交易、不使用 COMMIT。
    SELECT jsonb_agg(to_jsonb(v) ORDER BY v.index_name) INTO final_indexes
    FROM (
        WITH expected(index_name,table_name,columns) AS (VALUES
            ('idx_education_history','candidate_education',ARRAY['candidate_id','created_at','deleted_at']),
            ('idx_cte_history','candidate_cte',ARRAY['candidate_id','created_at','deleted_at']),
            ('idx_certificate_history','teacher_certificate',ARRAY['candidate_id','created_at','deleted_at']),
            ('idx_experience_history','candidate_experience',ARRAY['candidate_id','created_at','deleted_at']),
            ('idx_application_session_subject','exam_application',ARRAY['session_id','subject_id'])
        ), actual AS (
            SELECT c.relname::text AS index_name,t.relname::text AS table_name,
                   i.indexrelid AS index_oid,i.indisvalid,i.indisready,i.indislive,
                   am.amname,i.indpred IS NULL AS not_partial,i.indexprs IS NULL AS not_expression,
                   i.indnatts=i.indnkeyatts AS no_include,NOT i.indisunique AS nonunique,
                   ARRAY(SELECT pg_get_indexdef(i.indexrelid,k,true)
                         FROM generate_series(1,i.indnkeyatts::int) AS g(k) ORDER BY k) AS columns,
                   pg_get_indexdef(i.indexrelid) AS index_definition
            FROM pg_catalog.pg_index i
            JOIN pg_catalog.pg_class c ON c.oid=i.indexrelid
            JOIN pg_catalog.pg_class t ON t.oid=i.indrelid
            JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
            JOIN pg_catalog.pg_namespace tn ON tn.oid=t.relnamespace
            JOIN pg_catalog.pg_am am ON am.oid=c.relam
            WHERE n.nspname='public' AND tn.nspname='public'
        )
        SELECT e.index_name,a.index_oid,a.index_definition,
               coalesce(a.indisvalid AND a.indisready AND a.indislive AND a.table_name=e.table_name
                   AND a.columns=e.columns AND a.amname='btree' AND a.not_partial AND a.not_expression
                   AND a.no_include AND a.nonunique,false) AS passed
        FROM expected e LEFT JOIN actual a USING(index_name)
        WHERE current_database()='teacher_selection_bench'
        ORDER BY e.index_name
    ) AS v;
    IF coalesce(jsonb_array_length(final_indexes),0) <> 5 OR EXISTS (
        SELECT 1 FROM jsonb_array_elements(final_indexes) AS t(v)
        WHERE (v->>'passed')::boolean IS DISTINCT FROM true
    ) THEN
        RAISE EXCEPTION '五個既有索引完整性驗證未通過';
    END IF;
    RAISE NOTICE 'FINAL_INDEX_CHECK: %',jsonb_pretty(final_indexes);
    RAISE NOTICE 'A_STATUS=SUCCESS；原始索引已恢復，五個索引驗證通過。';
EXCEPTION WHEN OTHERS THEN
    -- 外層 EXCEPTION 子交易會回滾此 DO 內的變更，再顯示第一個真正的錯誤。
    -- 不重新拋出錯誤，避免預期可捕捉的失敗留下 aborted transaction。
    -- 注意：取消查詢等特殊錯誤仍可能需要客戶端 ROLLBACK。
    GET STACKED DIAGNOSTICS
        diagnostic_state = RETURNED_SQLSTATE,
        diagnostic_message = MESSAGE_TEXT,
        diagnostic_detail = PG_EXCEPTION_DETAIL,
        diagnostic_hint = PG_EXCEPTION_HINT,
        diagnostic_context = PG_EXCEPTION_CONTEXT;
    RAISE WARNING 'A_STATUS=FAILED | SQLSTATE=% | MESSAGE=%', diagnostic_state, diagnostic_message;
    RAISE WARNING 'DETAIL=% | HINT=% | CONTEXT=%', diagnostic_detail, diagnostic_hint, diagnostic_context;
END;
$experiment_a$;
