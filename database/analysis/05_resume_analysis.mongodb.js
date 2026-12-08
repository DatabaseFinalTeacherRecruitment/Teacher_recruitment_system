/* global use, db */
// 3.3.5 — VS Code MongoDB Playground 版（取代 mongosh 版）
// 僅查詢 teacher_selection_bench.resume_snapshots；不修改原始文件、集合、索引。
// 用途：統計履歷修改頻率、trigger、changes；作為履歷更新提醒的參考。
// 操作：先選 CHECK，確認型別、格式及重複時間無異常；再依序改成 A/B/C/D，按 Run All。
// 初始基準 = 每位考生最早快照；不假定其 trigger 名稱，也不等同網站實際操作次數。
// 依已確認的 snapshot_at 字串型別設計；時間字串須是無時區的 ISO 格式。
use('teacher_selection_bench');
const QUERY = 'CHECK'; // CHECK、A、B、C、D、TYPES、FIELDS

const preflight = [
    {$group: {_id: {
        candidate_id: {$type: '$candidate_id'},
        snapshot_at: {$type: '$snapshot_at'},
        trigger: {$type: '$trigger'},
        changes: {$type: '$changes'}
    }, document_count: {$sum: 1}}},
    {$sort: {document_count: -1}}
];
const fieldNames = [
    {$project: {fields: {$objectToArray: '$$ROOT'}}},
    {$unwind: '$fields'},
    {$group: {_id: '$fields.k', document_count: {$sum: 1}}},
    {$sort: {_id: 1}}
];
// 支援 PostgreSQL 式本地 ISO 字串（T 或空白），微秒補到 6 位。
// BSON Date 保持原型別；兩類不可混用。字串的合法性由 inspect 檢查。
const localPattern = /^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(\.\d{1,6})?$/;
const badTime = [
    {$match: {$expr: {$eq: [{$type: '$snapshot_at'}, 'string']}}},
    {$match: {snapshot_at: {$not: localPattern}}},
    {$count: 'noncanonical_string_times'}
];
const normalize = [{$set: {_analysis_time: {$cond: [
    {$eq: [{$type: '$snapshot_at'}, 'string']},
    {$let: {vars: {parts: {$split: [{$replaceOne: {input: '$snapshot_at', find: ' ', replacement: 'T'}}, '.']}}, in: {
        $concat: [{$arrayElemAt: ['$$parts', 0]}, '.', {$substrBytes: [{$concat: [{$ifNull: [{$arrayElemAt: ['$$parts', 1]}, '']}, '000000']}, 0, 6]}]
    }}},
    '$snapshot_at'
]}}}];
const normalizedDuplicates = [...normalize,
    {$group: {_id: {candidate_id: '$candidate_id', t: '$_analysis_time'}, n: {$sum: 1}}},
    {$match: {n: {$gt: 1}}}, {$count: 'duplicate_normalized_times'}
];
const phase = [...normalize,
    {$setWindowFields: {partitionBy: '$candidate_id', sortBy: {_analysis_time: 1}, output: {_analysis_order: {$documentNumber: {}}}}},
    {$set: {_analysis_phase: {$cond: [{$eq: ['$_analysis_order', 1]}, 'initial_snapshot', 'subsequent_snapshot']}}}
];
// A：每人先計數，之後依後續快照次數分組；保留 0 次者。
const A = [...phase,
    {$group: {_id: '$candidate_id', modification_count: {$sum: {$cond: [{$eq: ['$_analysis_phase', 'subsequent_snapshot']}, 1, 0]}}}},
    {$group: {_id: '$modification_count', candidate_count: {$sum: 1}}},
    {$setWindowFields: {output: {total_candidates: {$sum: '$candidate_count', window: {documents: ['unbounded', 'unbounded']}}}}},
    {$project: {_id: 0, modification_count: '$_id', candidate_count: 1, candidate_pct: {$round: [{$multiply: [100, {$divide: ['$candidate_count', '$total_candidates']}]}, 2]}}},
    {$sort: {modification_count: 1}}
];
// B：真正的 trigger 欄位；缺少欄位也保留，勿用 changes 冒充。
const B = [...phase,
    {$group: {_id: {phase: '$_analysis_phase', trigger_type: {$type: '$trigger'}, trigger: {$ifNull: ['$trigger', null]}}, snapshot_count: {$sum: 1}}},
    {$project: {_id: 0, phase: '$_id.phase', trigger_type: '$_id.trigger_type', trigger: '$_id.trigger', snapshot_count: 1}},
    {$sort: {phase: 1, snapshot_count: -1, trigger_type: 1, trigger: 1}}
];
// C：changes 陣列；同一文件同一類別的重複值分別顯示次數與文件數。
const C = [...phase,
    {$match: {$expr: {$isArray: '$changes'}}},
    {$unwind: '$changes'},
    {$group: {_id: {snapshot: '$_id', phase: '$_analysis_phase', change: '$changes'}, occurrences: {$sum: 1}}},
    {$group: {_id: {phase: '$_id.phase', change: '$_id.change'}, change_occurrences: {$sum: '$occurrences'}, snapshot_count: {$sum: 1}}},
    {$project: {_id: 0, phase: '$_id.phase', change: '$_id.change', change_occurrences: 1, snapshot_count: 1}},
    {$sort: {phase: 1, change_occurrences: -1, change: 1}}
];
// D：對帳；含沒有 changes 或空陣列的文件數，以及陣列元素總數。
const D = [...phase,
    {$group: {_id: null, total_snapshots: {$sum: 1}, candidate_count: {$sum: {$cond: [{$eq: ['$_analysis_phase', 'initial_snapshot']}, 1, 0]}},
        initial_snapshots: {$sum: {$cond: [{$eq: ['$_analysis_phase', 'initial_snapshot']}, 1, 0]}},
        subsequent_snapshots: {$sum: {$cond: [{$eq: ['$_analysis_phase', 'subsequent_snapshot']}, 1, 0]}},
        initial_change_occurrences: {$sum: {$cond: [{$eq: ['$_analysis_phase', 'initial_snapshot']}, {$cond: [{$isArray: '$changes'}, {$size: '$changes'}, 0]}, 0]}},
        subsequent_change_occurrences: {$sum: {$cond: [{$eq: ['$_analysis_phase', 'subsequent_snapshot']}, {$cond: [{$isArray: '$changes'}, {$size: '$changes'}, 0]}, 0]}},
        missing_or_nonarray_changes: {$sum: {$cond: [{$isArray: '$changes'}, 0, 1]}},
        empty_changes_arrays: {$sum: {$cond: [{$isArray: '$changes'}, {$cond: [{$eq: [{$size: '$changes'}, 0]}, 1, 0]}, 0]}}
    }}, {$project: {_id: 0}}
];

// CHECK：只輸出統計結果，不輸出考生 ID 或履歷內容。
// 有資料異常時先停下核對；不能直接執行 A–D。
const stringKeys = {$match: {$expr: {$and: [
    {$eq: [{$type: '$candidate_id'}, 'string']},
    {$ne: ['$candidate_id', '']},
    {$eq: [{$type: '$snapshot_at'}, 'string']}
]}}};
const canonicalTimes = {$match: {snapshot_at: localPattern}};
const CHECK = [{$facet: {
    types: preflight,
    invalid_keys: [{$match: {$expr: {$or: [
        {$ne: [{$type: '$candidate_id'}, 'string']},
        {$eq: ['$candidate_id', '']},
        {$ne: [{$type: '$snapshot_at'}, 'string']}
    ]}}}, {$count: 'documents'}],
    malformed_times: badTime,
    invalid_calendar_times: [stringKeys, canonicalTimes,
        {$match: {$expr: {$eq: [{$convert: {input: '$snapshot_at', to: 'date', onError: null, onNull: null}}, null]}}},
        {$count: 'documents'}],
    duplicate_normalized_times: [stringKeys, canonicalTimes, ...normalizedDuplicates],
    invalid_changes: [{$match: {$expr: {$not: [{$isArray: '$changes'}]}}}, {$count: 'documents'}],
    invalid_trigger: [{$match: {$expr: {$ne: [{$type: '$trigger'}, 'string']}}}, {$count: 'documents'}]
}}];
const pipelines = {CHECK, A, B, C, D, TYPES: preflight, FIELDS: fieldNames};
if (!Object.prototype.hasOwnProperty.call(pipelines, QUERY)) {
    throw new Error('QUERY 必須為 CHECK、A、B、C、D、TYPES 或 FIELDS');
}
// Playground 會將最後一個查詢的結果顯示於 Playground Result。
// $set 是聚合階段中的暫時欄位，並非更新資料庫。
db.getCollection('resume_snapshots').aggregate(pipelines[QUERY], {
    allowDiskUse: true, collation: {locale: 'simple'}
});
