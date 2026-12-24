select * from {{ ref('fact_production') }}
where GoodUnits + RejectedUnits <> ProducedUnits or RejectedUnits < 0 or GoodUnits < 0
