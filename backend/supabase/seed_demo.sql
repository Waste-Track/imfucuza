-- Demo data for the pilot recording and testers. NOT for production use beyond
-- the pilot: it creates fake riders and households so the map, auto-assign and
-- leaderboard have something to show.
--
-- Safe to run more than once: demo rows are keyed by phone prefix
-- (+23320 90xxxx riders, +23320 91xxxx households) and skipped if already there.
-- Points are granted through real double-entry ledger postings, so the
-- leaderboard counts them exactly as it counts earned points.
--
-- Run it in the Supabase SQL editor for the shared project, or with psql.
-- To remove the demo data later, see the DELETE block at the end (commented out).

begin;

-- Pilot zones (no-op if they already exist).
insert into engine.zones (name, lat, lng, radius_m, ussd_index) values
  ('Madina Market', 5.6830, -0.1660, 600, 1),
  ('Redco',         5.6905, -0.1690, 700, 2),
  ('Estate',        5.6760, -0.1600, 700, 3),
  ('Adenta',        5.7000, -0.1580, 900, 4)
on conflict (name) do nothing;

-- 15 demo riders, on duty, each with a fresh GPS fix near a pilot zone, so
-- auto-assign has riders to choose from.
do $$
declare
  i int;
  z record;
  uid uuid;
  rid uuid;
  zone_ids smallint[];
  blat double precision;
  blng double precision;
begin
  select array_agg(id order by ussd_index) into zone_ids from engine.zones;
  if zone_ids is null then
    raise exception 'no zones: run the zone insert above first';
  end if;
  for i in 1..15 loop
    if exists (select 1 from engine.users
                where phone_e164 = '+2332090' || lpad(i::text, 5, '0')) then
      continue;
    end if;
    select * into z from engine.zones
      where id = zone_ids[1 + (i % array_length(zone_ids, 1))];
    blat := z.lat + ((i % 5) - 2) * 0.0015;
    blng := z.lng + ((i % 3) - 1) * 0.0015;
    insert into engine.users
      (auth_user_id, role, phone_e164, name,
       consent_version, consent_at, consent_channel, status)
    values
      (gen_random_uuid(), 'rider', '+2332090' || lpad(i::text, 5, '0'), 'Demo Rider ' || i,
       '2026-10-v1', now(), 'paper', 'active')
    returning id into uid;
    insert into engine.riders (user_id, channel, on_duty, duty_since, max_active_jobs)
    values (uid, 'pwa', true, now(), 2)
    returning id into rid;
    insert into engine.rider_locations
      (rider_id, source, lat, lng, accuracy_m, reported_at, received_at)
    values (rid, 'gps', blat, blng, 10, now(), now());
  end loop;
end $$;

-- 30 demo households, placed in the pilot zones and opted in to the leaderboard
-- with a display name. Names combine a short first and last list into 30 unique
-- letter-only names (the leaderboard rejects digits).
do $$
declare
  i int;
  z record;
  uid uuid;
  hid uuid;
  zone_ids smallint[];
  firsts text[] := array['Ama', 'Kofi', 'Esi', 'Yaw', 'Abena', 'Kwame'];
  lasts  text[] := array['Mensah', 'Owusu', 'Asante', 'Boateng', 'Adjei'];
  nm text;
  blat double precision;
  blng double precision;
begin
  select array_agg(id order by ussd_index) into zone_ids from engine.zones;
  for i in 1..30 loop
    if exists (select 1 from engine.users
                where phone_e164 = '+2332091' || lpad(i::text, 5, '0')) then
      continue;
    end if;
    select * into z from engine.zones
      where id = zone_ids[1 + (i % array_length(zone_ids, 1))];
    blat := z.lat + ((i % 7) - 3) * 0.0012;
    blng := z.lng + ((i % 5) - 2) * 0.0012;
    nm := firsts[1 + (i % 6)] || ' ' || lasts[1 + (i % 5)];
    begin
      insert into engine.users
        (auth_user_id, role, phone_e164, name,
         consent_version, consent_at, consent_channel, status)
      values
        (gen_random_uuid(), 'household', '+2332091' || lpad(i::text, 5, '0'), nm,
         '2026-10-v1', now(), 'paper', 'active')
      returning id into uid;
      insert into engine.households
        (user_id, zone_id, lat, lng,
         leaderboard_name, leaderboard_consent_version, leaderboard_consent_at,
         leaderboard_consent_channel)
      values
        (uid, z.id, blat, blng, nm, '2026-10-lb1', now(), 'pwa');
    exception when unique_violation then
      -- A real household already owns this leaderboard name: skip this one.
      continue;
    end;
  end loop;
end $$;

-- Grant each demo household some points this month, through a real points_accrue
-- posting (debit points_issued, credit points_available:<household>), so the
-- leaderboard ranks them. Spread the amounts so the board is not flat.
do $$
declare
  h record;
  txn bigint;
  issued bigint;
  avail bigint;
  pts int;
begin
  insert into engine.ledger_accounts (code, unit, normal_side, allow_negative)
  values ('points_issued', 'PTS', 'debit', false)
  on conflict (code) do nothing;
  select id into issued from engine.ledger_accounts where code = 'points_issued';

  for h in
    select hh.id, row_number() over (order by u.phone_e164) as rn
      from engine.households hh
      join engine.users u on u.id = hh.user_id
     where u.phone_e164 like '+2332091%'
  loop
    if exists (select 1 from engine.ledger_transactions
                where idempotency_key = 'seed-points:' || h.id) then
      continue;
    end if;
    pts := 50 + ((h.rn * 37) % 600);
    insert into engine.ledger_accounts (code, unit, normal_side, allow_negative)
    values ('points_available:' || h.id, 'PTS', 'credit', false)
    on conflict (code) do nothing;
    select id into avail from engine.ledger_accounts
      where code = 'points_available:' || h.id;
    insert into engine.ledger_transactions (kind, unit, idempotency_key, memo)
    values ('points_accrue', 'PTS', 'seed-points:' || h.id, 'demo seed')
    returning id into txn;
    insert into engine.ledger_entries (txn_id, account_id, side, amount) values
      (txn, issued, 'debit', pts),
      (txn, avail, 'credit', pts);
  end loop;
end $$;

commit;

-- Summary of what was seeded.
select
  (select count(*) from engine.users where phone_e164 like '+2332090%') as demo_riders,
  (select count(*) from engine.users where phone_e164 like '+2332091%') as demo_households,
  (select count(*) from engine.ledger_transactions
    where idempotency_key like 'seed-points:%') as point_grants;

-- To remove the demo data later, run this (commented out so it never runs by accident):
--
-- begin;
-- delete from engine.rider_locations rl using engine.riders r, engine.users u
--   where rl.rider_id = r.id and r.user_id = u.id and u.phone_e164 like '+2332090%';
-- delete from engine.riders r using engine.users u
--   where r.user_id = u.id and u.phone_e164 like '+2332090%';
-- -- Points and households are left in place: ledger rows are append-only by design.
-- -- Suspend the demo households instead so they drop off the active leaderboard:
-- update engine.users set status = 'suspended' where phone_e164 like '+2332091%';
-- delete from engine.users where phone_e164 like '+2332090%';
-- commit;
