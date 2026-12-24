/* ==========================================================================
   FactoryPulse 360 — Power Query M Transformations Library
   Compatible with: Microsoft Power BI & Excel Get & Transform
   ========================================================================== */

// --------------------------------------------------------------------------
// 1. ENVIRONMENT PARAMETER: DataRootPath
// --------------------------------------------------------------------------
// Define as a parameter in Power Query Editor:
// Name: DataRootPath
// Type: Text
// Value: absolute path to the generated handoff directory

let
    DataRootPath = "SET_BI_HANDOFF_DIRECTORY" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]
in
    DataRootPath;


// --------------------------------------------------------------------------
// 2. DIMENSION TRANSFORMATIONS
// --------------------------------------------------------------------------

// DimDate
let
    Source = Csv.Document(File.Contents(DataRootPath & "\dimensions\DimDate.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"Changed Type" = Table.TransformColumnTypes(#"Promoted Headers",{
        {"DateKey", Int64.Type},
        {"Date", type date},
        {"Year", Int64.Type},
        {"Month", Int64.Type},
        {"Day", Int64.Type},
        {"Week", Int64.Type},
        {"IsWeekend", Int64.Type}
    }, "en-US")
in
    #"Changed Type";

// DimShift
let
    Source = Csv.Document(File.Contents(DataRootPath & "\dimensions\DimShift.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"Changed Type" = Table.TransformColumnTypes(#"Promoted Headers",{
        {"ShiftKey", Int64.Type},
        {"ShiftId", Int64.Type},
        {"ShiftName", type text},
        {"StartTime", type text},
        {"EndTime", type text},
        {"ScheduledMinutes", type number}
    }, "en-US")
in
    #"Changed Type";

// DimLine
let
    Source = Csv.Document(File.Contents(DataRootPath & "\dimensions\DimLine.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"Changed Type" = Table.TransformColumnTypes(#"Promoted Headers",{
        {"LineKey", Int64.Type},
        {"LineId", Int64.Type},
        {"LineName", type text}
    }, "en-US")
in
    #"Changed Type";

// DimMachine
let
    Source = Csv.Document(File.Contents(DataRootPath & "\dimensions\DimMachine.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"Changed Type" = Table.TransformColumnTypes(#"Promoted Headers",{
        {"MachineKey", Int64.Type},
        {"MachineId", type text},
        {"LineKey", Int64.Type},
        {"CellId", Int64.Type},
        {"MachineName", type text},
        {"StageSequence", Int64.Type},
        {"IsEndOfLine", Int64.Type}
    }, "en-US")
in
    #"Changed Type";

// DimProduct
let
    Source = Csv.Document(File.Contents(DataRootPath & "\dimensions\DimProduct.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"Changed Type" = Table.TransformColumnTypes(#"Promoted Headers",{
        {"ProductKey", Int64.Type},
        {"ProductId", type text},
        {"ProductFamily", type text},
        {"ProductName", type text},
        {"IdealCycleTimeSeconds", type number},
        {"IdealCycleTimeMinutes", type number}
    }, "en-US")
in
    #"Changed Type";

// DimReason
let
    Source = Csv.Document(File.Contents(DataRootPath & "\dimensions\DimReason.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"Changed Type" = Table.TransformColumnTypes(#"Promoted Headers",{
        {"ReasonKey", Int64.Type},
        {"ReasonCode", type text},
        {"ReasonCategory", type text},
        {"ReasonDescription", type text}
    }, "en-US")
in
    #"Changed Type";


// --------------------------------------------------------------------------
// 3. FACT TRANSFORMATIONS
// --------------------------------------------------------------------------

// FactProduction
let
    Source = Csv.Document(File.Contents(DataRootPath & "\facts\FactProduction.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"Changed Type" = Table.TransformColumnTypes(#"Promoted Headers",{
        {"ProductionKey", Int64.Type},
        {"DateKey", Int64.Type},
        {"ShiftKey", Int64.Type},
        {"MachineKey", Int64.Type},
        {"ProductKey", Int64.Type},
        {"TargetUnits", Int64.Type},
        {"ProducedUnits", Int64.Type},
        {"GoodUnits", Int64.Type},
        {"RejectedUnits", Int64.Type}
    }, "en-US")
in
    #"Changed Type";

// FactDowntime
let
    Source = Csv.Document(File.Contents(DataRootPath & "\facts\FactDowntime.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"Changed Type" = Table.TransformColumnTypes(#"Promoted Headers",{
        {"DowntimeKey", Int64.Type},
        {"DateKey", Int64.Type},
        {"ShiftKey", Int64.Type},
        {"MachineKey", Int64.Type},
        {"ReasonKey", Int64.Type},
        {"DowntimeMinutes", type number},
        {"Planned", Int64.Type}
    }, "en-US")
in
    #"Changed Type";

// FactQuality
let
    Source = Csv.Document(File.Contents(DataRootPath & "\facts\FactQuality.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"Changed Type" = Table.TransformColumnTypes(#"Promoted Headers",{
        {"QualityKey", Int64.Type},
        {"DateKey", Int64.Type},
        {"ShiftKey", Int64.Type},
        {"MachineKey", Int64.Type},
        {"ProductKey", Int64.Type},
        {"DefectReasonKey", Int64.Type},
        {"DefectCount", Int64.Type}
    }, "en-US")
in
    #"Changed Type";

// FactEnergy
let
    Source = Csv.Document(File.Contents(DataRootPath & "\facts\FactEnergy.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"Changed Type" = Table.TransformColumnTypes(#"Promoted Headers",{
        {"EnergyKey", Int64.Type},
        {"DateKey", Int64.Type},
        {"ShiftKey", Int64.Type},
        {"MachineKey", Int64.Type},
        {"EnergyKWh", type number}
    }, "en-US")
in
    #"Changed Type";

// FactSensor
let
    Source = Csv.Document(File.Contents(DataRootPath & "\facts\FactSensor.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"Changed Type" = Table.TransformColumnTypes(#"Promoted Headers",{
        {"SensorKey", Int64.Type},
        {"DateKey", Int64.Type},
        {"MachineKey", Int64.Type},
        {"SensorName", type text},
        {"SensorValue", type number},
        {"external_machine_id", type text},
        {"is_external", Int64.Type},
        {"UDI", Int64.Type}
    }, "en-US")
in
    #"Changed Type";

// FactDQExceptions
let
    Source = Csv.Document(File.Contents(DataRootPath & "\exceptions\FactDQExceptions.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"Changed Type" = Table.TransformColumnTypes(#"Promoted Headers",{
        {"ExceptionKey", Int64.Type},
        {"ExecutionTimestamp", type text},
        {"SourceTable", type text},
        {"RecordIdentifier", type text},
        {"RuleViolated", type text},
        {"Severity", type text},
        {"Disposition", type text},
        {"Description", type text},
        {"RawPayload", type text},
        {"RuleField", type text}
    }, "en-US")
in
    #"Changed Type";

// reconciliation_report (disconnected)
let
    Source = Csv.Document(File.Contents(DataRootPath & "\reconciliation_report.csv"),
        [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Headers,{
        {"Metric", type text},
        {"SourceTotal", type number},
        {"AggregatedTotal", type number},
        {"Variance", type number},
        {"AbsoluteTolerance", type number},
        {"Status", type text}
    }, "en-US")
in
    Typed;
