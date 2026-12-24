select f.event_id
from {{ ref('fact_observations') }} f
left join {{ ref('mart_calibrated_sensor') }} m using (event_id)
where f.stream = 'sensor'
group by f.event_id
having count(m.event_id) <> 1
