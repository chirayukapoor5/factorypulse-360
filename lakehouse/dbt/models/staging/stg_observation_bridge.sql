-- The runner resolves this list from successfully materialized Delta batches.
select *
from read_parquet([
  {% for path in var('observation_paths') %}
    '{{ path }}'{% if not loop.last %},{% endif %}
  {% endfor %}
])
