select f.event_id, f.event_timestamp, f.event_date, f.machine_id, d.configuration_key,
       f.reading_value as raw_temperature_c, f.reading_value + d.calibration_offset_c as temperature_c
from {{ ref('fact_observations') }} f
join {{ ref('dim_sensor_configuration') }} d
    on d.machine_id = f.machine_id
   and f.event_timestamp >= d.valid_from
   and (f.event_timestamp < d.valid_to or d.valid_to is null)
where f.stream = 'sensor'
