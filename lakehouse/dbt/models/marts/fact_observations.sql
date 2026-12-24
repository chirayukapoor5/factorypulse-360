{{ config(materialized='incremental', unique_key='event_id', incremental_strategy='delete+insert') }}

select *
from {{ ref('stg_observation_bridge') }}
{% if is_incremental() %}
where batch_id in (
    {% for batch in var('new_batches') %}
        '{{ batch }}'{% if not loop.last %},{% endif %}
    {% else %}
        null
    {% endfor %}
)
{% endif %}
