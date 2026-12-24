with production as (
    select p.DateKey, p.ShiftKey, p.MachineKey, sum(p.TargetUnits) as TargetUnits,
           sum(p.ProducedUnits) as TotalUnits, sum(p.GoodUnits) as GoodUnits,
           sum(p.RejectedUnits) as RejectedUnits,
           sum(p.ProducedUnits * product.IdealCycleTimeMinutes) as IdealProductionMinutes,
           sum(p.GoodUnits * product.IdealCycleTimeMinutes) as IdealGoodMinutes
    from {{ ref('fact_production') }} p
    join {{ ref('dim_product') }} product using (ProductKey)
    group by p.DateKey, p.ShiftKey, p.MachineKey
), downtime as (
    select DateKey, ShiftKey, MachineKey,
           sum(DowntimeMinutes) filter (where Planned = 1) as PlannedMaintenanceMinutes,
           sum(DowntimeMinutes) filter (where Planned = 0) as UnplannedDowntimeMinutes
    from {{ ref('fact_downtime') }}
    group by DateKey, ShiftKey, MachineKey
), energy as (
    select DateKey, ShiftKey, MachineKey, sum(EnergyKWh) as TotalEnergyKWh
    from {{ ref('fact_energy') }}
    group by DateKey, ShiftKey, MachineKey
), shifts as (
    select d.DateKey, d.Date, s.ShiftKey, s.ShiftName, m.MachineKey, m.MachineName,
           l.LineKey, l.LineName, s.ScheduledMinutes as ScheduledProductionMinutes,
           dwn.MachineKey is not null as HasDowntime,
           p.MachineKey is not null as HasProduction, e.MachineKey is not null as HasEnergy,
           greatest(0, s.ScheduledMinutes - coalesce(dwn.PlannedMaintenanceMinutes, 0)) as PlannedProductionMinutes,
           coalesce(dwn.PlannedMaintenanceMinutes, 0) as PlannedMaintenanceMinutes,
           coalesce(dwn.UnplannedDowntimeMinutes, 0) as UnplannedDowntimeMinutes,
           coalesce(p.IdealProductionMinutes, 0) as IdealProductionMinutes,
           coalesce(p.IdealGoodMinutes, 0) as IdealGoodMinutes,
           coalesce(p.TargetUnits, 0) as TargetUnits, coalesce(p.TotalUnits, 0) as TotalUnits,
           coalesce(p.GoodUnits, 0) as GoodUnits, coalesce(p.RejectedUnits, 0) as RejectedUnits,
           coalesce(e.TotalEnergyKWh, 0) as TotalEnergyKWh
    from {{ ref('dim_date') }} d
    cross join {{ ref('dim_shift') }} s
    cross join {{ ref('dim_machine') }} m
    join {{ ref('dim_line') }} l on m.LineKey = l.LineKey
    left join production p on (p.DateKey, p.ShiftKey, p.MachineKey) = (d.DateKey, s.ShiftKey, m.MachineKey)
    left join downtime dwn on (dwn.DateKey, dwn.ShiftKey, dwn.MachineKey) = (d.DateKey, s.ShiftKey, m.MachineKey)
    left join energy e on (e.DateKey, e.ShiftKey, e.MachineKey) = (d.DateKey, s.ShiftKey, m.MachineKey)
)
select *, greatest(0, PlannedProductionMinutes - UnplannedDowntimeMinutes) as OperatingMinutes
from shifts
