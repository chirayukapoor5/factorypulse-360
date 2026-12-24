let
    Source = Csv.Document(File.Contents(DataRootPath & "\pipeline_status.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Row = Table.PromoteHeaders(Source, [PromoteAllScalars=true]){0},
    Fields = {
        {"LastSuccessfulRefreshUTC", "Last successful refresh (UTC)"},
        {"LatestSourceEventUTC", "Latest source event (UTC)"},
        {"DataFreshnessHours", "Data freshness (hours)"},
        {"ObservationIngestedUTC", "Observation ingestion (UTC)"},
        {"FactoryRaw", "Factory source rows"},
        {"FactoryAccepted", "Factory accepted rows"},
        {"FactoryRejected", "Factory quarantined rows"},
        {"ObservationRaw", "Observation source rows"},
        {"ObservationAccepted", "Observation accepted rows"},
        {"ObservationRejected", "Observation quarantined rows"},
        {"DurationSeconds", "Execution duration (seconds)"},
        {"DataQualityStatus", "Data quality gate"},
        {"ReconciliationStatus", "KPI reconciliation"},
        {"RunId", "Run ID"}
    },
    Rows = List.Transform(List.Positions(Fields), each { _ + 1, Fields{_}{1}, Text.From(Record.Field(Row, Fields{_}{0}), "en-US") }),
    Result = #table(type table [SortOrder=Int64.Type, Metric=text, Value=text], Rows)
in
    Result
