select ShiftKey from {{ ref('dim_shift') }} where ScheduledMinutes <= 0
