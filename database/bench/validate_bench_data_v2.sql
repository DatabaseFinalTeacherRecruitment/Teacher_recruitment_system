-- 修正合成資料識別：原有展示資料也可能為 X 開頭，只辨識實際生成的 ID 範圍。
-- 3.4 大量資料驗證（唯讀）；只在 teacher_selection_bench 查看。
-- 分別反白執行 Query A、B、C、D。先確認 current_database()。
-- 不新增、刪除或更新任何資料，也不重建索引。合成資料以 X000000001–X000100000 及 10501–11406 識別。

-- Query A：全表、合成資料、原有資料筆數及預期新增量。
WITH counts AS (
    SELECT 'admin_user' AS table_name,count(*) AS total_count,0::bigint AS bench_count,0 AS expected_new FROM public.admin_user
    UNION ALL SELECT 'subject',count(*),0,0 FROM public.subject
    UNION ALL SELECT 'candidate_account',count(*),count(*) FILTER(WHERE (candidate_id ~ '^X[0-9]{9}$' AND candidate_id COLLATE "C" BETWEEN 'X000000001' AND 'X000100000')),100000 FROM public.candidate_account
    UNION ALL SELECT 'candidate_profile',count(*),count(*) FILTER(WHERE (candidate_id ~ '^X[0-9]{9}$' AND candidate_id COLLATE "C" BETWEEN 'X000000001' AND 'X000100000')),130000 FROM public.candidate_profile
    UNION ALL SELECT 'candidate_education',count(*),count(*) FILTER(WHERE (candidate_id ~ '^X[0-9]{9}$' AND candidate_id COLLATE "C" BETWEEN 'X000000001' AND 'X000100000')),250000 FROM public.candidate_education
    UNION ALL SELECT 'candidate_cte',count(*),count(*) FILTER(WHERE (candidate_id ~ '^X[0-9]{9}$' AND candidate_id COLLATE "C" BETWEEN 'X000000001' AND 'X000100000')),90000 FROM public.candidate_cte
    UNION ALL SELECT 'teacher_certificate',count(*),count(*) FILTER(WHERE (candidate_id ~ '^X[0-9]{9}$' AND candidate_id COLLATE "C" BETWEEN 'X000000001' AND 'X000100000')),70000 FROM public.teacher_certificate
    UNION ALL SELECT 'candidate_experience',count(*),count(*) FILTER(WHERE (candidate_id ~ '^X[0-9]{9}$' AND candidate_id COLLATE "C" BETWEEN 'X000000001' AND 'X000100000')),60000 FROM public.candidate_experience
    UNION ALL SELECT 'exam_session',count(*),count(*) FILTER(WHERE session_id ~ '^(10[5-9]|11[0-4])0[1-6]$'),60 FROM public.exam_session
    UNION ALL SELECT 'session_subject_quota',count(*),count(*) FILTER(WHERE session_id ~ '^(10[5-9]|11[0-4])0[1-6]$'),1800 FROM public.session_subject_quota
    UNION ALL SELECT 'exam_application',count(*),count(*) FILTER(WHERE (candidate_id ~ '^X[0-9]{9}$' AND candidate_id COLLATE "C" BETWEEN 'X000000001' AND 'X000100000')),600000 FROM public.exam_application
    UNION ALL SELECT 'application_coi_declaration',count(*),count(*) FILTER(WHERE (a.candidate_id ~ '^X[0-9]{9}$' AND a.candidate_id COLLATE "C" BETWEEN 'X000000001' AND 'X000100000')),0
        FROM public.application_coi_declaration d JOIN public.exam_application a USING(application_id)
)
SELECT *,total_count-bench_count AS original_count,bench_count=expected_new AS count_ok
FROM counts WHERE current_database()='teacher_selection_bench' ORDER BY table_name;

-- Query B：每項以異常筆數表示，除「測試資料存在」外，全部預期為 0。
-- 只檢查合成批次，原有 CSV 的異常不應與生成器混為一談。
WITH a AS (
    SELECT * FROM public.exam_application WHERE (candidate_id ~ '^X[0-9]{9}$' AND candidate_id COLLATE "C" BETWEEN 'X000000001' AND 'X000100000')
), s AS (
    SELECT * FROM public.exam_session WHERE session_id ~ '^(10[5-9]|11[0-4])0[1-6]$'
), c AS (
    SELECT * FROM public.candidate_account WHERE (candidate_id ~ '^X[0-9]{9}$' AND candidate_id COLLATE "C" BETWEEN 'X000000001' AND 'X000100000')
), p AS (
    SELECT * FROM public.candidate_profile WHERE (candidate_id ~ '^X[0-9]{9}$' AND candidate_id COLLATE "C" BETWEEN 'X000000001' AND 'X000100000')
), e AS (
    SELECT * FROM public.candidate_education WHERE (candidate_id ~ '^X[0-9]{9}$' AND candidate_id COLLATE "C" BETWEEN 'X000000001' AND 'X000100000')
), q AS (
    SELECT * FROM public.session_subject_quota WHERE session_id ~ '^(10[5-9]|11[0-4])0[1-6]$'
), group_counts AS (
    SELECT a.session_id,a.subject_id,q.quota,count(*) AS n,
           count(*) FILTER(WHERE is_paid) AS paid,
           count(*) FILTER(WHERE prelim_result='通過') AS passed,
           count(*) FILTER(WHERE secondary_result='正取') AS admitted,
           count(*) FILTER(WHERE secondary_result='備取') AS waitlisted,
           count(*) FILTER(WHERE secondary_result='正取' AND secondary_rank IS NOT NULL) AS admitted_rank_count,
           count(*) FILTER(WHERE secondary_result='備取' AND secondary_rank IS NOT NULL) AS wait_rank_count,
           min(secondary_rank) FILTER(WHERE secondary_result='正取') AS admitted_min,
           max(secondary_rank) FILTER(WHERE secondary_result='正取') AS admitted_max,
           min(secondary_rank) FILTER(WHERE secondary_result='備取') AS wait_min,
           max(secondary_rank) FILTER(WHERE secondary_result='備取') AS wait_max
    FROM a JOIN q USING(session_id,subject_id) GROUP BY a.session_id,a.subject_id,q.quota
), reranked AS (
    SELECT a.*,q.quota,
           row_number() OVER(PARTITION BY a.session_id,a.subject_id ORDER BY is_paid DESC,prelim_score DESC NULLS LAST,candidate_id) AS pr,
           row_number() OVER(PARTITION BY a.session_id,a.subject_id ORDER BY is_secondary_qualified DESC,secondary_score DESC NULLS LAST,candidate_id) AS sr
    FROM a JOIN q USING(session_id,subject_id)
), history_checks AS (
    SELECT a.application_id,
        (SELECT max(p.version) FROM public.candidate_profile p WHERE p.candidate_id=a.candidate_id AND p.updated_at<=a.applied_at) AS expected_version,
        a.profile_version,
        s.require_teaching_cert AND NOT EXISTS(
            SELECT 1 FROM public.teacher_certificate t WHERE t.candidate_id=a.candidate_id AND t.subject_id=a.subject_id
              AND t.created_at<=a.applied_at AND (t.deleted_at IS NULL OR a.applied_at<t.deleted_at) AND t.issue_date<=a.applied_at::date
        ) AS missing_cert,
        s.require_cte AND NOT EXISTS(
            SELECT 1 FROM public.candidate_cte t WHERE t.candidate_id=a.candidate_id AND t.subject_id=a.subject_id
              AND t.created_at<=a.applied_at AND (t.deleted_at IS NULL OR a.applied_at<t.deleted_at)
        ) AS missing_cte,
        s.require_bachelor AND NOT EXISTS(
            SELECT 1 FROM public.candidate_education t WHERE t.candidate_id=a.candidate_id AND t.degree_level IN ('學士','碩士','博士')
              AND t.edu_status='畢業' AND t.graduation_year_month<=to_char(a.applied_at,'YYYYMM')
              AND t.created_at<=a.applied_at AND (t.deleted_at IS NULL OR a.applied_at<t.deleted_at)
        ) AS missing_bachelor
    FROM a JOIN s USING(session_id)
), violations AS (
    SELECT '01_batch_exists' AS check_name, CASE WHEN (SELECT count(*) FROM c)=100000 AND (SELECT count(*) FROM a)=600000 THEN 0 ELSE 1 END::bigint AS violation_count
    UNION ALL SELECT '02_candidate_id_range',count(*) FROM generate_series(1,100000) AS g(n) LEFT JOIN c ON c.candidate_id='X'||lpad(g.n::text,9,'0') WHERE c.candidate_id IS NULL
    UNION ALL SELECT '03_mixed_demo_bench_applications',count(*) FROM public.exam_application
        WHERE ((candidate_id ~ '^X[0-9]{9}$' AND candidate_id COLLATE "C" BETWEEN 'X000000001' AND 'X000100000')) <> (session_id ~ '^(10[5-9]|11[0-4])0[1-6]$')
    UNION ALL SELECT '04_duplicate_candidate_session',count(*) FROM (SELECT candidate_id,session_id FROM a GROUP BY 1,2 HAVING count(*)>1) z
    UNION ALL SELECT '05_six_applications_six_years',count(*) FROM (SELECT c.candidate_id FROM c LEFT JOIN a USING(candidate_id) GROUP BY c.candidate_id HAVING count(a.application_id)<>6 OR count(DISTINCT left(a.session_id,3))<>6) z
    UNION ALL SELECT '06_missing_application_fk',count(*) FROM a LEFT JOIN public.candidate_profile p ON p.candidate_id=a.candidate_id AND p.version=a.profile_version LEFT JOIN q ON q.session_id=a.session_id AND q.subject_id=a.subject_id WHERE p.candidate_id IS NULL OR q.session_id IS NULL
    UNION ALL SELECT '07_registration_window',count(*) FROM a JOIN s USING(session_id) WHERE NOT (applied_at BETWEEN registration_start_at AND registration_end_at)
    UNION ALL SELECT '08_session_dates_or_open_flags',count(*) FROM s WHERE NOT (inquiry_start_at<=registration_start_at AND registration_start_at<registration_end_at AND registration_end_at<=prelim_exam_date::timestamp AND prelim_exam_date<=secondary_exam_date AND secondary_exam_date::timestamp<=inquiry_end_at) OR (is_ticket_open AND ticket_open_at IS NULL) OR (is_prelim_open AND prelim_open_at IS NULL) OR (is_secondary_open AND secondary_open_at IS NULL)
    UNION ALL SELECT '09_thirty_subjects_per_session',count(*) FROM (SELECT s.session_id FROM s LEFT JOIN q USING(session_id) GROUP BY s.session_id HAVING count(q.subject_id)<>30 OR count(*) FILTER(WHERE q.subject_id='EN')<>1) z
    UNION ALL SELECT '10_quota_or_fixed_threshold',count(*) FROM q WHERE quota<=0 OR prelim_threshold IS NOT NULL OR secondary_threshold IS NOT NULL
    UNION ALL SELECT '11_profile_version_at_application',count(*) FROM history_checks WHERE profile_version IS DISTINCT FROM expected_version
    UNION ALL SELECT '12_missing_required_certificate',count(*) FROM history_checks WHERE missing_cert
    UNION ALL SELECT '13_missing_required_cte_same_subject',count(*) FROM history_checks WHERE missing_cte
    UNION ALL SELECT '14_missing_required_bachelor',count(*) FROM history_checks WHERE missing_bachelor
    UNION ALL SELECT '15_account_before_profile',count(*) FROM p JOIN c USING(candidate_id) WHERE c.created_at>=p.updated_at
    UNION ALL SELECT '16_profile_versions_contiguous',count(*) FROM (SELECT c.candidate_id FROM c LEFT JOIN p USING(candidate_id) GROUP BY c.candidate_id HAVING min(p.version) IS DISTINCT FROM 1 OR count(p.version)<>max(p.version) OR count(p.version)=0) z
    UNION ALL SELECT '17_profile_time_order',count(*) FROM (SELECT updated_at,lag(updated_at) OVER(PARTITION BY candidate_id ORDER BY version) AS prev FROM p) z WHERE updated_at<=prev
    UNION ALL SELECT '18_education_timeline',count(*) FROM e JOIN c USING(candidate_id) WHERE e.created_at<=c.created_at OR (deleted_at IS NOT NULL AND deleted_at<e.created_at) OR (edu_status='畢業' AND (graduation_year_month IS NULL OR graduation_year_month>to_char(e.created_at,'YYYYMM')))
    UNION ALL SELECT '19_education_replacement_pairs',count(*) FROM e old WHERE old.deleted_at IS NOT NULL AND NOT EXISTS(SELECT 1 FROM public.candidate_education new WHERE new.candidate_id=old.candidate_id AND new.degree_level=old.degree_level AND new.created_at=old.deleted_at AND new.edu_id<>old.edu_id)
    UNION ALL SELECT '20_education_deleted_count',abs(count(*)-20000) FROM e WHERE deleted_at IS NOT NULL
    UNION ALL SELECT '21_cte_timeline',count(*) FROM public.candidate_cte t JOIN c USING(candidate_id) WHERE t.created_at<=c.created_at OR (t.deleted_at IS NOT NULL AND t.deleted_at<t.created_at)
    UNION ALL SELECT '22_certificate_timeline',count(*) FROM public.teacher_certificate t JOIN c USING(candidate_id) WHERE t.created_at<=c.created_at OR t.issue_date>t.created_at::date OR (t.deleted_at IS NOT NULL AND t.deleted_at<t.created_at)
    UNION ALL SELECT '23_experience_timeline',count(*) FROM public.candidate_experience t JOIN c USING(candidate_id) WHERE t.created_at<=c.created_at OR t.start_date>t.created_at::date OR t.end_date<t.start_date OR (t.deleted_at IS NOT NULL AND t.deleted_at<t.created_at)
    UNION ALL SELECT '24_ticket_format_or_payment',count(*) FROM a WHERE (is_paid AND (ticket_number IS NULL OR ticket_number !~ ('^'||session_id||subject_id||'[0-9]{4}$'))) OR (NOT is_paid AND ticket_number IS NOT NULL)
    UNION ALL SELECT '25_duplicate_ticket',count(*) FROM (SELECT ticket_number FROM a WHERE ticket_number IS NOT NULL GROUP BY 1 HAVING count(*)>1) z
    UNION ALL SELECT '26_ticket_capacity',count(*) FROM group_counts WHERE n>9999
    UNION ALL SELECT '27_unpaid_has_results',count(*) FROM a WHERE NOT is_paid AND (prelim_score IS NOT NULL OR prelim_result IS NOT NULL OR is_secondary_qualified OR secondary_score IS NOT NULL OR secondary_result IS NOT NULL OR secondary_rank IS NOT NULL)
    UNION ALL SELECT '28_paid_prelim_missing_or_bad_score',count(*) FROM a WHERE is_paid AND (prelim_score IS NULL OR prelim_score NOT BETWEEN 0 AND 100 OR prelim_result IS NULL OR prelim_result NOT IN ('通過','未通過'))
    UNION ALL SELECT '29_secondary_consistency',count(*) FROM a WHERE is_secondary_qualified IS DISTINCT FROM coalesce(prelim_result='通過',false) OR (is_secondary_qualified AND (secondary_score IS NULL OR secondary_score NOT BETWEEN 0 AND 100 OR secondary_result IS NULL OR secondary_result NOT IN ('正取','備取','未錄取'))) OR (NOT is_secondary_qualified AND (secondary_score IS NOT NULL OR secondary_result IS NOT NULL OR secondary_rank IS NOT NULL))
    UNION ALL SELECT '30_secondary_rank_presence',count(*) FROM a WHERE (coalesce(secondary_result IN ('正取','備取'),false) IS DISTINCT FROM (secondary_rank IS NOT NULL)) OR secondary_rank<=0
    UNION ALL SELECT '31_duplicate_secondary_rank',count(*) FROM (SELECT session_id,subject_id,secondary_result,secondary_rank FROM a WHERE secondary_rank IS NOT NULL GROUP BY 1,2,3,4 HAVING count(*)>1) z
    UNION ALL SELECT '32_admission_counts_and_rank_ranges',count(*) FROM group_counts WHERE passed<>least(paid,3*quota) OR admitted<>least(passed,quota) OR waitlisted<>least(greatest(passed-quota,0),quota) OR admitted_rank_count<>admitted OR wait_rank_count<>waitlisted OR (admitted>0 AND (admitted_min<>1 OR admitted_max<>admitted)) OR (waitlisted>0 AND (wait_min<>1 OR wait_max<>waitlisted))
    UNION ALL SELECT '33_prelim_rank_rule',count(*) FROM reranked WHERE is_paid AND prelim_result IS DISTINCT FROM CASE WHEN pr<=3*quota THEN '通過' ELSE '未通過' END
    UNION ALL SELECT '34_secondary_rank_rule',count(*) FROM reranked WHERE is_secondary_qualified AND (secondary_result IS DISTINCT FROM CASE WHEN sr<=quota THEN '正取' WHEN sr<=2*quota THEN '備取' ELSE '未錄取' END OR secondary_rank IS DISTINCT FROM CASE WHEN sr<=quota THEN sr WHEN sr<=2*quota THEN sr-quota END)
    UNION ALL SELECT '35_subject_seed_count',abs(count(*)-43) FROM public.subject
    UNION ALL SELECT '36_test_A_historical_sample_missing',CASE WHEN EXISTS(SELECT 1 FROM e WHERE candidate_id='X000012345' AND created_at<=TIMESTAMP '2021-05-10 10:00:00' AND (deleted_at IS NULL OR TIMESTAMP '2021-05-10 10:00:00'<deleted_at) AND deleted_at IS NOT NULL) THEN 0 ELSE 1 END
    UNION ALL SELECT '37_test_B_application_sample_missing',CASE WHEN EXISTS(SELECT 1 FROM a WHERE session_id='11003' AND subject_id='EN') THEN 0 ELSE 1 END
)
SELECT check_name,violation_count,violation_count=0 AS passed FROM violations
WHERE current_database()='teacher_selection_bench' ORDER BY check_name;

-- Query C：五個既有索引應為 valid/ready，且 table、column order 正確。
WITH expected(index_name,table_name,columns) AS (VALUES
    ('idx_education_history','candidate_education',ARRAY['candidate_id','created_at','deleted_at']),
    ('idx_cte_history','candidate_cte',ARRAY['candidate_id','created_at','deleted_at']),
    ('idx_certificate_history','teacher_certificate',ARRAY['candidate_id','created_at','deleted_at']),
    ('idx_experience_history','candidate_experience',ARRAY['candidate_id','created_at','deleted_at']),
    ('idx_application_session_subject','exam_application',ARRAY['session_id','subject_id'])
), actual AS (
    SELECT i.relname::text AS index_name,t.relname::text AS table_name,x.indisvalid,x.indisready,
        am.amname, x.indpred IS NULL AS not_partial,
        ARRAY(SELECT pg_get_indexdef(x.indexrelid,j,true) FROM generate_series(1,x.indnkeyatts::int) j ORDER BY j) AS columns,
        pg_get_indexdef(x.indexrelid) AS index_definition
    FROM pg_catalog.pg_index x JOIN pg_catalog.pg_class i ON i.oid=x.indexrelid
    JOIN pg_catalog.pg_class t ON t.oid=x.indrelid JOIN pg_catalog.pg_namespace n ON n.oid=i.relnamespace
    JOIN pg_catalog.pg_am am ON am.oid=i.relam WHERE n.nspname='public'
)
SELECT e.index_name,a.table_name,a.index_definition,
    coalesce(a.indisvalid AND a.indisready AND a.table_name=e.table_name AND a.columns=e.columns AND a.amname='btree' AND a.not_partial,false) AS passed
FROM expected e LEFT JOIN actual a USING(index_name)
WHERE current_database()='teacher_selection_bench' ORDER BY e.index_name;

-- Query D1：實驗 A 樣本：舊學士只在歷史時點有效，修正版在現在有效。
SELECT edu_id,degree_level,school_name,created_at,deleted_at,
    created_at<=TIMESTAMP '2021-05-10 10:00:00' AND (deleted_at IS NULL OR TIMESTAMP '2021-05-10 10:00:00'<deleted_at) AS active_in_2021,
    deleted_at IS NULL AS active_now
FROM public.candidate_education WHERE current_database()='teacher_selection_bench' AND candidate_id='X000012345' ORDER BY created_at,edu_id;

-- Query D2：實驗 B 樣本規模；預期 >0，不先猜測實際執行時間。
SELECT count(*) AS sample_applications FROM public.exam_application
WHERE current_database()='teacher_selection_bench' AND session_id='11003' AND subject_id='EN';
