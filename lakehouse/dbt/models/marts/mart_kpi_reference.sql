-- Each group rolls up additive inputs. The V2 names are the export contract.
{% set scopes = [
    ('Factory', "'All machines'", ''),
    ('Line', 'LineName', 'group by LineKey, LineName'),
    ('Shift', 'ShiftName', 'group by ShiftKey, ShiftName'),
    ('Machine', 'MachineName', 'group by MachineKey, MachineName'),
    ('Date', 'Date', 'group by Date'),
    ('Date/Line/Shift', "Date || ' / ' || LineName || ' / ' || ShiftName",
     'group by Date, LineKey, LineName, ShiftKey, ShiftName')
] %}
{% for scope, entity, grouping in scopes %}
select '{{ scope }}' as Scope, {{ entity }} as Entity,
    count(*) as ScheduledMachineShifts,
    coalesce(sum(cast(HasProduction as integer)), 0) as ProductionObservedShifts,
    coalesce(sum(cast(HasDowntime as integer)), 0) as DowntimeObservedShifts,
    coalesce(sum(cast(HasEnergy as integer)), 0) as EnergyObservedShifts,
    sum(ScheduledProductionMinutes) as ScheduledProductionMinutes,
    sum(PlannedProductionMinutes) as PlannedProductionMinutes,
    sum(OperatingMinutes) as OperatingMinutes,
    sum(PlannedMaintenanceMinutes + UnplannedDowntimeMinutes) as DowntimeMinutes,
    sum(IdealProductionMinutes) as IdealProductionMinutes,
    sum(IdealGoodMinutes) as IdealGoodMinutes,
    sum(TargetUnits) as TargetUnits, sum(TotalUnits) as TotalUnits,
    sum(GoodUnits) as GoodUnits, sum(RejectedUnits) as RejectedUnits,
    sum(TotalEnergyKWh) as TotalEnergyKWh,
    sum(OperatingMinutes) * 100.0 / nullif(sum(PlannedProductionMinutes), 0) as AvailabilityPct,
    sum(IdealProductionMinutes) * 100.0 / nullif(sum(OperatingMinutes), 0) as PerformancePct,
    sum(GoodUnits) * 100.0 / nullif(sum(TotalUnits), 0) as QualityPct,
    sum(RejectedUnits) * 100.0 / nullif(sum(TotalUnits), 0) as ScrapRatePct,
    sum(IdealGoodMinutes) * 100.0 / nullif(sum(PlannedProductionMinutes), 0) as OEE_Pct,
    sum(TotalEnergyKWh) / nullif(sum(GoodUnits), 0) as EnergyIntensity_kWhPerUnit,
    sum(TotalUnits - TargetUnits) as TargetVarianceUnits,
    sum(TotalUnits - TargetUnits) * 100.0 / nullif(sum(TargetUnits), 0) as TargetVariancePct
from {{ ref('int_machine_shift') }}
{{ grouping }}
{% if not loop.last %} union all {% endif %}
{% endfor %}
