with quality as (
    select DateKey, ShiftKey, MachineKey, ProductKey, sum(DefectCount) as Defects
    from {{ ref('fact_quality') }}
    group by DateKey, ShiftKey, MachineKey, ProductKey
), pairing as (
    select coalesce(p.ProductKey, q.ProductKey) as ProductKey, p.ProducedUnits, q.Defects,
           p.ProductionKey is not null as has_production, q.ProductKey is not null as has_quality
    from {{ ref('fact_production') }} p
    full outer join quality q using (DateKey, ShiftKey, MachineKey, ProductKey)
)
select d.ProductFamily, count(*) filter (where has_production and has_quality) as MatchedGrains,
       count(*) filter (where not has_production) as QualityOnlyGrains,
       count(*) filter (where not has_quality) as ProductionOnlyGrains,
       sum(Defects) filter (where not has_production) as UnmatchedDefects,
       sum(Defects) filter (where has_production and has_quality) * 100.0 /
            nullif(sum(ProducedUnits) filter (where has_production and has_quality), 0) as MatchedDefectRatePct
from pairing join {{ ref('dim_product') }} d using (ProductKey)
group by d.ProductFamily
