select * from {{ ref('fact_observations') }}
where (stream = 'weather' and machine_id is not null)
   or (stream = 'sensor' and (machine_id is null or firmware_revision is null))
