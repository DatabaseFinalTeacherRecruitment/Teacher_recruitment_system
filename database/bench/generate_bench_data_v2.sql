-- 修正合成資料識別：原有展示資料也可能為 X 開頭，只辨識實際生成的 ID 範圍。
-- 3.4 大量測試資料生成；只可在本機 teacher_selection_bench 執行。
-- PostgreSQL；依 schema(3).sql + extras.sql。只新增合成資料，不刪除或更新展示資料。
-- 整份執行一次；若已生成則拒絕重跑，不自動清除。不更動 MongoDB。
-- 100000 新考生、600000 報名；固定 seed 字串 0.42 的 MD5 作可重現的偽亂數。
-- 以下 DO 是單一交易性敘述。任何錯誤皆回滾新增資料（identity sequence 可能跳號）。
-- 請勿只反白執行中間片段。不要在網站連線的資料庫執行。
DO $bench$
DECLARE
    n_accounts CONSTANT integer := 100000;
    demo_hash text;
    inserted bigint;
BEGIN
    IF current_database() <> 'teacher_selection_bench' THEN
        RAISE EXCEPTION '拒絕執行：目前資料庫為 %，必須是 teacher_selection_bench', current_database();
    END IF;
    -- 避免兩個生成作業同時執行；不影響展示 DB。
    PERFORM pg_advisory_xact_lock(3400600);
    IF (SELECT count(*) FROM public.subject) <> 43
       OR NOT EXISTS (SELECT 1 FROM public.subject WHERE subject_id = 'EN') THEN
        RAISE EXCEPTION '科目未完整初始化（預期 43 科，含 EN）';
    END IF;
    IF (SELECT count(*) FROM public.candidate_account) < 1000
       OR NOT EXISTS (SELECT 1 FROM public.exam_application) THEN
        RAISE EXCEPTION '展示資料尚未完整匯入，請先檢查 bench，不要直接重置';
    END IF;
    IF EXISTS (SELECT 1 FROM public.candidate_account WHERE (candidate_id ~ '^X[0-9]{9}$' AND candidate_id COLLATE "C" BETWEEN 'X000000001' AND 'X000100000'))
       OR EXISTS (SELECT 1 FROM public.exam_session WHERE session_id ~ '^(10[5-9]|11[0-4])0[1-6]$') THEN
        RAISE EXCEPTION '合成 ID / 場次範圍已被使用；拒絕重跑，既有資料不變';
    END IF;
    IF (SELECT count(*) FROM pg_catalog.pg_indexes WHERE schemaname='public'
          AND indexname IN ('idx_education_history','idx_cte_history','idx_certificate_history',
                            'idx_experience_history','idx_application_session_subject')) <> 5 THEN
        RAISE EXCEPTION 'extras.sql 的五個索引尚未完整存在，先核對初始化';
    END IF;
    SELECT password_hash INTO demo_hash FROM public.candidate_account ORDER BY candidate_id LIMIT 1;
    -- 沿用展示用雜湊，避免十萬次 bcrypt；只允許隔離的測試 DB，不應公開登入。
    CREATE TEMP TABLE bench_subject ON COMMIT DROP AS
        SELECT subject_id, row_number() OVER (ORDER BY (subject_id='EN') DESC, subject_id)::int AS sn
        FROM public.subject ORDER BY (subject_id='EN') DESC, subject_id LIMIT 30;
    CREATE TEMP TABLE bench_candidate ON COMMIT DROP AS
        SELECT n, 'X'||lpad(n::text,9,'0') AS candidate_id,
               b.subject_id, 1978+n%14 AS birth_year,
               n%10<7 AS has_cert, n%10<9 AS has_cte
        FROM generate_series(1,n_accounts) AS g(n)
        JOIN bench_subject b ON b.sn = ((n-1)/100)%30+1;
    INSERT INTO public.candidate_account(candidate_id,password_hash,created_at)
        SELECT candidate_id,demo_hash,TIMESTAMP '2015-09-01 08:00:00' FROM bench_candidate ORDER BY n;
    GET DIAGNOSTICS inserted = ROW_COUNT;
    IF inserted <> n_accounts THEN RAISE EXCEPTION '帳號筆數錯誤'; END IF;

    -- 個資：100000 初版 + 25000 第二版 + 5000 第三版；日期跨越報名年份。
    INSERT INTO public.candidate_profile(candidate_id,version,email,last_name,first_name,gender,
        phone_number,birth_date,contact_address,permanent_address,military_status,internship_school,photo_url,updated_at)
    SELECT c.candidate_id,v.version,'bench'||c.n||'-v'||v.version||'@example.invalid','測試','考生'||c.n,
           CASE WHEN c.n%2=0 THEN '女' ELSE '男' END,
           '0000000000',make_date(c.birth_year,1+c.n%12,1+c.n%28),
           '效能測試地址 V'||v.version,'效能測試地址',CASE WHEN c.n%2=0 THEN '免役' ELSE '役畢' END,
           NULL,'/bench/placeholder.png',v.updated_at
    FROM bench_candidate c CROSS JOIN (VALUES
        (1,TIMESTAMP '2015-09-02 08:00:00'),(2,TIMESTAMP '2020-01-01 08:00:00'),
        (3,TIMESTAMP '2023-01-01 08:00:00')) v(version,updated_at)
    WHERE v.version=1 OR (v.version=2 AND c.n%4=0) OR (v.version=3 AND c.n%20=0);

    -- 學歷：高中、學士各十萬；三萬碩士；二萬學士舊列於 2022 同時刪除並建立新版。
    -- 合成校名標為測試，非真實個資；畢業日期在履歷建立之前。
    INSERT INTO public.candidate_education(candidate_id,degree_level,school_name,major_department,
        edu_status,graduation_year_month,created_at,deleted_at)
    SELECT c.candidate_id,v.degree_level,v.school_name,v.major_department,'畢業',
           (c.birth_year+v.grad_age)::text||'06',v.created_at,
           CASE WHEN v.kind=2 AND c.n%5=0 THEN TIMESTAMP '2022-01-01 08:00:00' END
    FROM bench_candidate c CROSS JOIN (VALUES
        (1,'高中','效能測試高中','普通科',18,TIMESTAMP '2015-09-03 08:00:00'),
        (2,'學士','效能測試大學','教育學系',22,TIMESTAMP '2015-09-04 08:00:00'),
        (3,'碩士','效能測試大學','教育研究所',24,TIMESTAMP '2015-09-05 08:00:00'),
        (4,'學士','效能測試大學（修正版）','教育學系',22,TIMESTAMP '2022-01-01 08:00:00')
    ) v(kind,degree_level,school_name,major_department,grad_age,created_at)
    WHERE v.kind IN (1,2) OR (v.kind=3 AND c.n%10<3) OR (v.kind=4 AND c.n%5=0);

    INSERT INTO public.candidate_cte(candidate_id,cert_number,program_school,te_credits,has_special_edu_credits,
        subject_id,subject_credits,created_at)
    SELECT candidate_id,'BENCH-CTE-'||n,'效能測試大學',26,true,subject_id,40,TIMESTAMP '2015-09-06 08:00:00'
    FROM bench_candidate WHERE has_cte;
    INSERT INTO public.teacher_certificate(candidate_id,certificate_number,subject_id,issue_date,created_at)
    SELECT candidate_id,'BENCH-TC-'||n,subject_id,DATE '2015-08-20',TIMESTAMP '2015-09-07 08:00:00'
    FROM bench_candidate WHERE has_cert;
    INSERT INTO public.candidate_experience(candidate_id,school_name,job_title,start_date,end_date,created_at)
    SELECT candidate_id,'效能測試中學','代理教師',DATE '2015-09-01',NULL,TIMESTAMP '2015-09-08 08:00:00'
    FROM bench_candidate WHERE n%10<6;

    -- 10501–11406，十年、每年六場；每場固定開 30 科（含 EN），供公平重現實驗。
    CREATE TEMP TABLE bench_session ON COMMIT DROP AS
    SELECT y,slot,(105+y)::text||lpad(slot::text,2,'0') AS session_id,
           make_date(2016+y,2*slot-1,10)::timestamp+INTERVAL '8 hours' AS reg_start
    FROM generate_series(0,9) g(y) CROSS JOIN generate_series(1,6) s(slot);
    INSERT INTO public.exam_session(session_id,session_name,inquiry_start_at,inquiry_end_at,
        registration_start_at,registration_end_at,prelim_exam_date,secondary_exam_date,
        require_teaching_cert,require_cte,require_bachelor,fee,is_ticket_open,ticket_open_at,
        is_prelim_open,prelim_open_at,is_secondary_open,secondary_open_at)
    SELECT session_id,'BENCH 效能測試場次 '||session_id,reg_start-INTERVAL '7 days',reg_start+INTERVAL '60 days',
           reg_start,reg_start+INTERVAL '14 days',(reg_start+INTERVAL '21 days')::date,
           (reg_start+INTERVAL '28 days')::date,slot<=2,slot BETWEEN 3 AND 4,true,600,
           true,reg_start+INTERVAL '15 days',true,reg_start+INTERVAL '22 days',true,reg_start+INTERVAL '29 days'
    FROM bench_session;
    INSERT INTO public.session_subject_quota(session_id,subject_id,quota,prelim_threshold,secondary_threshold)
    SELECT s.session_id,b.subject_id,5+(s.y*6+s.slot+b.sn)%16,NULL,NULL
    FROM bench_session s CROSS JOIN bench_subject b;

    -- 每人 6 個不同年份各報一場（一定不重複）；按持有資格挑合法場次。
    -- 具教師證者可選 1–6 場；僅 CTE 者選 3–6；皆無者選 5–6。
    -- MD5 的不同 bytes 產生可重現的報名時間、繳費與兩階段分數；不依賴實體掃描順序。
    CREATE TEMP TABLE bench_application ON COMMIT DROP AS
    WITH choices AS (
        SELECT c.*,k,s.session_id,s.reg_start,q.quota,
               decode(md5('0.42:'||c.n||':'||s.session_id),'hex') AS h
        FROM bench_candidate c CROSS JOIN generate_series(0,5) g(k)
        JOIN bench_session s ON s.y=(c.n/1000+(c.n/10)%10+3*(c.n%10)+k)%10 AND s.slot=CASE
            WHEN c.has_cert THEN 1+(c.n/10+k)%6
            WHEN c.has_cte THEN 3+(c.n/10+k)%4
            ELSE 5+(c.n/10+k)%2 END
        JOIN public.session_subject_quota q ON q.session_id=s.session_id AND q.subject_id=c.subject_id
    ), times AS (
        SELECT *,reg_start+((get_byte(h,0)::bigint*16777216+get_byte(h,1)*65536+
               get_byte(h,2)*256+get_byte(h,3))%1209601)*INTERVAL '1 second' AS applied_at,
               get_byte(h,4)<230 AS is_paid,
               (40+((get_byte(h,5)*256+get_byte(h,6))%6001)/100.0)::numeric(5,2) AS pscore,
               (40+((get_byte(h,7)*256+get_byte(h,8))%6001)/100.0)::numeric(5,2) AS sscore
        FROM choices
    ), first_rank AS (
        SELECT *,row_number() OVER (PARTITION BY session_id,subject_id ORDER BY applied_at,candidate_id) AS ticket_seq,
               row_number() OVER (PARTITION BY session_id,subject_id ORDER BY is_paid DESC,pscore DESC,candidate_id) AS pr,
               CASE WHEN n%20=0 AND applied_at>=TIMESTAMP '2023-01-01 08:00:00' THEN 3
                    WHEN n%4=0 AND applied_at>=TIMESTAMP '2020-01-01 08:00:00' THEN 2 ELSE 1 END AS profile_version
        FROM times
    ), qualified AS (
        SELECT *,is_paid AND pr<=3*quota AS secondary_ok FROM first_rank
    ), second_rank AS (
        SELECT *,row_number() OVER (PARTITION BY session_id,subject_id ORDER BY secondary_ok DESC,sscore DESC,candidate_id) AS sr
        FROM qualified
    )
    SELECT candidate_id,profile_version,session_id,subject_id,is_paid,ticket_seq,applied_at,
           CASE WHEN is_paid THEN pscore END AS prelim_score,
           CASE WHEN is_paid THEN CASE WHEN secondary_ok THEN '通過' ELSE '未通過' END END AS prelim_result,
           secondary_ok AS is_secondary_qualified,
           CASE WHEN secondary_ok THEN sscore END AS secondary_score,
           CASE WHEN secondary_ok THEN CASE WHEN sr<=quota THEN '正取' WHEN sr<=2*quota THEN '備取' ELSE '未錄取' END END AS secondary_result,
           CASE WHEN secondary_ok THEN CASE WHEN sr<=quota THEN sr WHEN sr<=2*quota THEN sr-quota END END AS secondary_rank
    FROM second_rank;
    IF (SELECT count(*) FROM bench_application) <> 6*n_accounts THEN RAISE EXCEPTION '報名筆數錯誤'; END IF;
    IF EXISTS (SELECT 1 FROM bench_application WHERE ticket_seq>9999) THEN RAISE EXCEPTION '四位准考證流水號不足'; END IF;
    -- 合成錄取規則：初試取付費前 3×quota；複試正取 quota、備取 quota。
    -- 只是效能測試情境，不是宣稱網站實際倍數。分數相同依 candidate_id 決定順序。
    INSERT INTO public.exam_application(candidate_id,profile_version,session_id,subject_id,is_paid,ticket_number,
        prelim_score,prelim_result,is_secondary_qualified,secondary_score,secondary_result,secondary_rank,applied_at)
    SELECT candidate_id,profile_version,session_id,subject_id,is_paid,
           CASE WHEN is_paid THEN session_id||subject_id||lpad(ticket_seq::text,4,'0') END,
           prelim_score,prelim_result,is_secondary_qualified,secondary_score,secondary_result,secondary_rank::smallint,applied_at
    FROM bench_application ORDER BY session_id,subject_id,applied_at,candidate_id;
    GET DIAGNOSTICS inserted = ROW_COUNT;
    IF inserted <> 6*n_accounts THEN RAISE EXCEPTION '實際新增報名筆數錯誤'; END IF;

    -- 更新查詢規劃器統計資訊；既有索引保留。COI / admin / subject 不增加資料。
    ANALYZE public.candidate_account;
    ANALYZE public.candidate_profile;
    ANALYZE public.candidate_education;
    ANALYZE public.candidate_cte;
    ANALYZE public.teacher_certificate;
    ANALYZE public.candidate_experience;
    ANALYZE public.exam_session;
    ANALYZE public.session_subject_quota;
    ANALYZE public.exam_application;
    RAISE NOTICE '完成：新增 % 位考生、% 筆報名；請執行 validate_bench_data.sql', n_accounts,inserted;
END;
$bench$;
