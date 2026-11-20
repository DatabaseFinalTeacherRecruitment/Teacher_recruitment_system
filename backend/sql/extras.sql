-- 後端額外建立的索引（不更動 database/schema.sql 的表格定義）
-- 計畫書 2.4：明細可建 (candidate_id, created_at, deleted_at) 索引，加速依報名時間還原履歷
CREATE INDEX IF NOT EXISTS idx_education_history  ON candidate_education  (candidate_id, created_at, deleted_at);
CREATE INDEX IF NOT EXISTS idx_cte_history        ON candidate_cte        (candidate_id, created_at, deleted_at);
CREATE INDEX IF NOT EXISTS idx_certificate_history ON teacher_certificate (candidate_id, created_at, deleted_at);
CREATE INDEX IF NOT EXISTS idx_experience_history ON candidate_experience (candidate_id, created_at, deleted_at);
-- 管理端依場次、科別查報名名單
CREATE INDEX IF NOT EXISTS idx_application_session_subject ON exam_application (session_id, subject_id);
