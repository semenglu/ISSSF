-- Q1: schedule for a selected group and local calendar date (Europe/Moscow).
SELECT e.id, e.version, g.name AS study_group, s.name AS subject,
       t.full_name, r.building, r.number, e.starts_at, e.ends_at, src.url
FROM schedule_entries e
JOIN study_groups g ON g.id=e.group_id
JOIN subjects s ON s.id=e.subject_id
JOIN teachers t ON t.id=e.teacher_id
JOIN departments d ON d.id=t.department_id
JOIN rooms r ON r.id=e.room_id
JOIN sources src ON src.id=e.source_id
WHERE e.published AND g.published AND s.published AND t.published
  AND d.published AND r.published AND src.published
  AND EXISTS (SELECT 1 FROM sources WHERE id=g.source_id AND published)
  AND EXISTS (SELECT 1 FROM sources WHERE id=s.source_id AND published)
  AND EXISTS (SELECT 1 FROM sources WHERE id=t.source_id AND published)
  AND EXISTS (SELECT 1 FROM sources WHERE id=d.source_id AND published)
  AND EXISTS (SELECT 1 FROM sources WHERE id=r.source_id AND published)
  AND e.group_id=:group_id
  AND e.starts_at >= (CAST(:on_date AS date)::timestamp AT TIME ZONE 'Europe/Moscow')
  AND e.starts_at < ((CAST(:on_date AS date)+1)::timestamp AT TIME ZONE 'Europe/Moscow')
ORDER BY e.starts_at;

-- Q2: :can_staff is set by the server, never by the client.
SELECT m.id, m.version, m.title, m.body, src.url,
       ts_rank_cd(to_tsvector('russian',m.title || ' ' || m.body),
                  websearch_to_tsquery('russian',:q)) AS rank
FROM materials m JOIN sources src ON src.id=m.source_id
WHERE m.published AND src.published
  AND (m.visibility='all' OR :can_staff)
  AND to_tsvector('russian',m.title || ' ' || m.body)
      @@ websearch_to_tsquery('russian',:q)
ORDER BY rank DESC, m.id LIMIT 20;

-- Q3: record history for an authorized staff member or administrator.
SELECT version, data_json, actor_id, changed_at
FROM record_versions
WHERE entity=:entity AND record_id=:record_id
ORDER BY version;
