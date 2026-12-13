-- MON-3: a daily slow-day alert. Supabase Cron enqueues one job a day; the
-- Engine's tick drains it and, if the day's pickups were slow, sends a
-- supervisor an SMS. Enqueuing is a plain insert, so it needs no Vault secret.
-- Ticks-stopped is watched by an external monitor, not here.

create function engine.enqueue_completion_alert() returns void
language sql
set search_path = ''
as $$
  insert into engine.jobs (kind, dedupe_key)
  values ('monitoring.completion_alert', 'completion-alert:' || current_date)
  on conflict (dedupe_key) do nothing;
$$;

revoke execute on function engine.enqueue_completion_alert() from public;

-- 07:00, inside staging's ticking hours, so the job drains promptly.
select cron.schedule(
  'monitoring-completion-alert',
  '0 7 * * *',
  $$select engine.enqueue_completion_alert()$$
);
