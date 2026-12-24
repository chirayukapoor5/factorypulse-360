-- The simulation supplies a stage flag but has no serial-unit routing.
-- Report final-stage observations separately from total machine-stage activity.
select d.Date, l.LineName, sum(p.ProducedUnits) as MachineStageUnits,
       sum(case when m.IsEndOfLine = 1 then p.GoodUnits else 0 end) as ObservedFinalStageGoodUnits
from {{ ref('fact_production') }} p
join {{ ref('dim_machine') }} m using (MachineKey)
join {{ ref('dim_line') }} l using (LineKey)
join {{ ref('dim_date') }} d using (DateKey)
group by d.Date, l.LineName
