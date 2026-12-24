-- The simulated sensor publishes its actual revision on each event.
-- A trusted manufacturing-time ordering also places late events in the right version.
with observed as (
    select machine_id, event_timestamp, event_id, firmware_revision
    from {{ ref('fact_observations') }}
    where stream = 'sensor'
), changes as (
    select *, lag(firmware_revision) over (
        partition by machine_id order by event_timestamp, event_id
    ) as previous_revision
    from observed
), versions as (
    select machine_id, firmware_revision, event_timestamp as valid_from,
           lead(event_timestamp) over (
               partition by machine_id order by event_timestamp, event_id
           ) as valid_to
    from changes
    where previous_revision is distinct from firmware_revision
)
select md5(concat_ws('|', machine_id, cast(valid_from as varchar))) as configuration_key,
       machine_id, firmware_revision, valid_from, valid_to, valid_to is null as is_current,
       case when firmware_revision = 'cal-v2' then -0.5 else 0.0 end as calibration_offset_c
from versions
