-- DSP-7: when a rider cancels, the dispatch window starts again from here.
alter table engine.pickup_requests add column dispatch_restarted_at timestamptz;
