-- sql/analytics.sql
-- FactoryPulse 360 - Curated Relational Warehouse Analytical Query Suite
-- All 9 queries use CTE pre-aggregations to eliminate Cartesian explosion, multi-fact data loss, and integer division.

-- ==============================================================================
-- Query 1: Production & OEE Summary by Date, Line, Shift
-- ==============================================================================
SELECT Date, LineName, ShiftName, TargetUnits, TotalUnits AS ProducedUnits, GoodUnits,
       RejectedUnits, PlannedMaintenanceMinutes + UnplannedDowntimeMinutes AS TotalDowntime,
       TotalEnergyKWh AS TotalEnergy, AvailabilityPct, PerformancePct, QualityPct,
       OEE_Pct, EnergyIntensity
FROM v_LineShiftOEE
ORDER BY Date, LineName, ShiftName;

-- ==============================================================================
-- Query 2: Downtime Pareto Analysis
-- ==============================================================================
WITH downtime_by_reason AS (
    SELECT
        r.ReasonCode,
        r.ReasonCategory,
        SUM(fd.DowntimeMinutes) AS TotalMinutes
    FROM FactDowntime fd
    JOIN DimReason r ON fd.ReasonKey = r.ReasonKey
    GROUP BY r.ReasonCode, r.ReasonCategory
),
ranked AS (
    SELECT
        ReasonCode,
        ReasonCategory,
        TotalMinutes,
        SUM(TotalMinutes) OVER (ORDER BY TotalMinutes DESC, ReasonCode ASC) AS CumulativeMinutes,
        SUM(TotalMinutes) OVER () AS GrandTotalMinutes
    FROM downtime_by_reason
)
SELECT
    ReasonCode,
    ReasonCategory,
    ROUND(TotalMinutes, 4) AS TotalMinutes,
    ROUND(CumulativeMinutes, 4) AS CumulativeMinutes,
    ROUND(TotalMinutes * 100.0 / NULLIF(GrandTotalMinutes, 0.0), 4) AS PctOfTotal,
    ROUND(CumulativeMinutes * 100.0 / NULLIF(GrandTotalMinutes, 0.0), 4) AS CumPct
FROM ranked
ORDER BY TotalMinutes DESC, ReasonCode ASC;

-- ==============================================================================
-- Query 3: Quality & Scrap Summary by Product Family (Defect rate per product family)
-- ==============================================================================
WITH qual_agg AS (
    SELECT
        dp.ProductFamily,
        SUM(fq.DefectCount) AS TotalDefects
    FROM FactQuality fq JOIN DimProduct dp USING (ProductKey)
    GROUP BY dp.ProductFamily
),
prod_agg AS (
    SELECT
        dp.ProductFamily,
        SUM(fp.TargetUnits) AS TargetUnits,
        SUM(fp.ProducedUnits) AS TotalProduced,
        SUM(fp.GoodUnits) AS TotalGood,
        SUM(fp.RejectedUnits) AS TotalRejected
    FROM FactProduction fp JOIN DimProduct dp USING (ProductKey)
    GROUP BY dp.ProductFamily
)
SELECT
    p.ProductFamily,
    COALESCE(pr.TotalProduced, 0) AS TotalProduced,
    COALESCE(pr.TotalGood, 0) AS TotalGood,
    COALESCE(pr.TotalRejected, 0) AS TotalRejected,
    COALESCE(q.TotalDefects, 0) AS TotalDefects,
    ROUND(COALESCE(q.TotalDefects, 0) * 100.0 / NULLIF(pr.TotalProduced, 0.0), 2) AS DefectRatePct,
    ROUND(COALESCE(pr.TotalRejected, 0) * 100.0 / NULLIF(pr.TotalProduced, 0.0), 2) AS RejectionRatePct,
    ROUND(COALESCE(pr.TotalGood, 0) * 100.0 / NULLIF(pr.TotalProduced, 0.0), 2) AS YieldPct
FROM (SELECT DISTINCT ProductFamily FROM DimProduct) p
LEFT JOIN prod_agg pr USING (ProductFamily)
LEFT JOIN qual_agg q USING (ProductFamily)
ORDER BY DefectRatePct DESC, p.ProductFamily ASC;

-- ==============================================================================
-- Query 4: Machine Energy Intensity Ranking (kWh per Good Unit per machine)
-- ==============================================================================
WITH energy_agg AS (
    SELECT
        fe.MachineKey,
        SUM(fe.EnergyKWh) AS EnergyKWh
    FROM FactEnergy fe
    GROUP BY fe.MachineKey
),
prod_agg AS (
    SELECT
        fp.MachineKey,
        SUM(fp.GoodUnits) AS GoodUnits
    FROM FactProduction fp
    GROUP BY fp.MachineKey
)
SELECT
    m.MachineName,
    l.LineName,
    m.CellId,
    ROUND(COALESCE(e.EnergyKWh, 0.0), 4) AS EnergyKWh,
    COALESCE(p.GoodUnits, 0) AS GoodUnits,
    ROUND(COALESCE(e.EnergyKWh, 0.0) * 1.0 / NULLIF(p.GoodUnits, 0), 4) AS kWhPerGoodUnit,
    RANK() OVER (ORDER BY (COALESCE(e.EnergyKWh, 0.0) * 1.0 / NULLIF(p.GoodUnits, 0)) DESC) AS EnergyIntensityRank
FROM DimMachine m
JOIN DimLine l ON m.LineKey = l.LineKey
LEFT JOIN energy_agg e ON m.MachineKey = e.MachineKey
LEFT JOIN prod_agg p ON m.MachineKey = p.MachineKey
ORDER BY kWhPerGoodUnit DESC, m.MachineName ASC;

-- ==============================================================================
-- Query 5: Seven-Day Rolling OEE Trend by Line
-- ==============================================================================
WITH daily AS (
    SELECT Date, LineName, SUM(IdealGoodMinutes) AS IdealGoodMinutes,
           SUM(PlannedProductionMinutes) AS PlannedProductionMinutes
    FROM v_LineShiftOEE
    GROUP BY Date, LineName
)
SELECT Date, LineName,
       IdealGoodMinutes * 100.0 / NULLIF(PlannedProductionMinutes, 0) AS OEE_Pct,
       SUM(IdealGoodMinutes) OVER rolling * 100.0 /
           NULLIF(SUM(PlannedProductionMinutes) OVER rolling, 0) AS OEE_7DayAvg
FROM daily
WINDOW rolling AS (PARTITION BY LineName ORDER BY Date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW)
ORDER BY LineName, Date;

-- ==============================================================================
-- Query 6: Target Variance & Attainment by Line and Shift
-- ==============================================================================
SELECT
    l.LineName,
    s.ShiftName,
    SUM(fp.TargetUnits) AS TargetUnits,
    SUM(fp.ProducedUnits) AS ProducedUnits,
    SUM(fp.GoodUnits) AS GoodUnits,
    SUM(fp.RejectedUnits) AS RejectedUnits,
    (SUM(fp.ProducedUnits) - SUM(fp.TargetUnits)) AS VarianceUnits,
    ROUND(( (SUM(fp.ProducedUnits) - SUM(fp.TargetUnits)) * 100.0 / NULLIF(SUM(fp.TargetUnits), 0) ), 2) AS VariancePct,
    ROUND(( SUM(fp.ProducedUnits) * 100.0 / NULLIF(SUM(fp.TargetUnits), 0) ), 2) AS AttainmentPct
FROM FactProduction fp
JOIN DimMachine m ON fp.MachineKey = m.MachineKey
JOIN DimLine l ON m.LineKey = l.LineKey
JOIN DimShift s ON fp.ShiftKey = s.ShiftKey
GROUP BY l.LineName, s.ShiftName
ORDER BY l.LineName, s.ShiftName;

-- ==============================================================================
-- Query 7: SQL Duplicate Detection (PK & composite business key validation)
-- ==============================================================================
SELECT 'FactProduction' AS TableName, 'ProductionKey' AS KeyChecked,
       COUNT(*) AS TotalRows,
       COUNT(DISTINCT ProductionKey) AS UniqueKeys,
       COUNT(*) - COUNT(DISTINCT ProductionKey) AS DuplicateCount
FROM FactProduction
UNION ALL
SELECT 'FactProduction' AS TableName, 'DateKey-ShiftKey-MachineKey-ProductKey' AS KeyChecked,
       COUNT(*) AS TotalRows,
       COUNT(DISTINCT DateKey || '-' || ShiftKey || '-' || MachineKey || '-' || ProductKey) AS UniqueKeys,
       COUNT(*) - COUNT(DISTINCT DateKey || '-' || ShiftKey || '-' || MachineKey || '-' || ProductKey) AS DuplicateCount
FROM FactProduction
UNION ALL
SELECT 'FactDowntime' AS TableName, 'DowntimeKey' AS KeyChecked,
       COUNT(*) AS TotalRows,
       COUNT(DISTINCT DowntimeKey) AS UniqueKeys,
       COUNT(*) - COUNT(DISTINCT DowntimeKey) AS DuplicateCount
FROM FactDowntime
UNION ALL
SELECT 'FactEnergy' AS TableName, 'EnergyKey' AS KeyChecked,
       COUNT(*) AS TotalRows,
       COUNT(DISTINCT EnergyKey) AS UniqueKeys,
       COUNT(*) - COUNT(DISTINCT EnergyKey) AS DuplicateCount
FROM FactEnergy
UNION ALL
SELECT 'FactEnergy' AS TableName, 'DateKey-ShiftKey-MachineKey' AS KeyChecked,
       COUNT(*) AS TotalRows,
       COUNT(DISTINCT DateKey || '-' || ShiftKey || '-' || MachineKey) AS UniqueKeys,
       COUNT(*) - COUNT(DISTINCT DateKey || '-' || ShiftKey || '-' || MachineKey) AS DuplicateCount
FROM FactEnergy
UNION ALL
SELECT 'FactQuality' AS TableName, 'QualityKey' AS KeyChecked,
       COUNT(*) AS TotalRows,
       COUNT(DISTINCT QualityKey) AS UniqueKeys,
       COUNT(*) - COUNT(DISTINCT QualityKey) AS DuplicateCount
FROM FactQuality;

-- ==============================================================================
-- Query 8: Data Quality Exception Register Breakdown
-- ==============================================================================
SELECT
    SourceTable,
    RuleViolated,
    Severity,
    Disposition,
    COUNT(*) AS ExceptionCount
FROM FactDQExceptions
GROUP BY SourceTable, RuleViolated, Severity, Disposition
ORDER BY ExceptionCount DESC, SourceTable ASC, RuleViolated ASC;

-- ==============================================================================
-- Query 9: Source vs Aggregated Reconciliation Audit
-- ==============================================================================
WITH
src_prod AS (
    SELECT
        SUM(TargetUnits) AS SrcTarget,
        SUM(ProducedUnits) AS SrcProduced,
        SUM(GoodUnits) AS SrcGood,
        SUM(RejectedUnits) AS SrcRejected
    FROM FactProduction
),
src_down AS (
    SELECT SUM(DowntimeMinutes) AS SrcDowntime FROM FactDowntime
),
src_energy AS (
    SELECT SUM(EnergyKWh) AS SrcEnergy FROM FactEnergy
),
src_qual AS (
    SELECT SUM(DefectCount) AS SrcDefects FROM FactQuality
),
src_dq AS (
    SELECT COUNT(*) AS SrcExceptions FROM FactDQExceptions
),
agg_p AS (
    SELECT
        SUM(TargetUnits) AS AggTarget,
        SUM(ProducedUnits) AS AggProduced,
        SUM(GoodUnits) AS AggGood,
        SUM(RejectedUnits) AS AggRejected
    FROM (
        SELECT fp.DateKey, fp.ShiftKey, m.LineKey,
               SUM(fp.TargetUnits) AS TargetUnits,
               SUM(fp.ProducedUnits) AS ProducedUnits,
               SUM(fp.GoodUnits) AS GoodUnits,
               SUM(fp.RejectedUnits) AS RejectedUnits
        FROM FactProduction fp
        JOIN DimMachine m ON fp.MachineKey = m.MachineKey
        GROUP BY fp.DateKey, fp.ShiftKey, m.LineKey
    )
),
agg_d AS (
    SELECT SUM(TotalDowntime) AS AggDowntime
    FROM (
        SELECT fd.DateKey, fd.ShiftKey, m.LineKey,
               SUM(fd.DowntimeMinutes) AS TotalDowntime
        FROM FactDowntime fd
        JOIN DimMachine m ON fd.MachineKey = m.MachineKey
        GROUP BY fd.DateKey, fd.ShiftKey, m.LineKey
    )
),
agg_e AS (
    SELECT SUM(TotalEnergy) AS AggEnergy
    FROM (
        SELECT fe.DateKey, fe.ShiftKey, m.LineKey,
               SUM(fe.EnergyKWh) AS TotalEnergy
        FROM FactEnergy fe
        JOIN DimMachine m ON fe.MachineKey = m.MachineKey
        GROUP BY fe.DateKey, fe.ShiftKey, m.LineKey
    )
),
agg_q AS (
    SELECT SUM(TotalDefects) AS AggDefects
    FROM (
        SELECT ProductKey, SUM(DefectCount) AS TotalDefects
        FROM FactQuality
        GROUP BY ProductKey
    )
),
agg_dq AS (
    SELECT SUM(ExceptionCount) AS AggExceptions
    FROM (
        SELECT SourceTable, RuleViolated, COUNT(*) AS ExceptionCount
        FROM FactDQExceptions
        GROUP BY SourceTable, RuleViolated
    )
),
reconciliation AS (
    SELECT 'TargetUnits' AS Metric, p_src.SrcTarget AS SourceTotal, p_agg.AggTarget AS AggregatedTotal FROM src_prod p_src, agg_p p_agg
    UNION ALL
    SELECT 'ProducedUnits' AS Metric, p_src.SrcProduced AS SourceTotal, p_agg.AggProduced AS AggregatedTotal FROM src_prod p_src, agg_p p_agg
    UNION ALL
    SELECT 'GoodUnits' AS Metric, p_src.SrcGood AS SourceTotal, p_agg.AggGood AS AggregatedTotal FROM src_prod p_src, agg_p p_agg
    UNION ALL
    SELECT 'RejectedUnits' AS Metric, p_src.SrcRejected AS SourceTotal, p_agg.AggRejected AS AggregatedTotal FROM src_prod p_src, agg_p p_agg
    UNION ALL
    SELECT 'DowntimeMinutes' AS Metric, d_src.SrcDowntime AS SourceTotal, d_agg.AggDowntime AS AggregatedTotal FROM src_down d_src, agg_d d_agg
    UNION ALL
    SELECT 'EnergyKWh' AS Metric, e_src.SrcEnergy AS SourceTotal, e_agg.AggEnergy AS AggregatedTotal FROM src_energy e_src, agg_e e_agg
    UNION ALL
    SELECT 'DefectCount' AS Metric, q_src.SrcDefects AS SourceTotal, q_agg.AggDefects AS AggregatedTotal FROM src_qual q_src, agg_q q_agg
    UNION ALL
    SELECT 'Exceptions' AS Metric, dq_src.SrcExceptions AS SourceTotal, dq_agg.AggExceptions AS AggregatedTotal FROM src_dq dq_src, agg_dq dq_agg
)
SELECT
    Metric,
    SourceTotal,
    AggregatedTotal,
    ROUND(ABS(SourceTotal - AggregatedTotal), 4) AS Variance,
    CASE
        WHEN ABS(COALESCE(SourceTotal, 0) - COALESCE(AggregatedTotal, 0)) <=
             CASE WHEN Metric IN ('DowntimeMinutes', 'EnergyKWh') THEN 1e-8 ELSE 0 END
        THEN 'BALANCED'
        ELSE 'UNBALANCED'
    END AS Status
FROM reconciliation;
