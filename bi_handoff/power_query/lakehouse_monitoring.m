// Power Query for the V3 Pipeline Monitoring page.
// Reuse the report's DataRootPath parameter and point it at the published handoff.
let
    Source = Csv.Document(File.Contents(DataRootPath & "\pipeline_status.csv"),
        [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Headers,{
        {"RunId", type text},
        {"LastSuccessfulRefreshUTC", type text},
        {"LatestSourceEventUTC", type text},
        {"DataFreshnessHours", type number},
        {"ObservationIngestedUTC", type text},
        {"FactoryRaw", Int64.Type},
        {"FactoryAccepted", Int64.Type},
        {"FactoryRejected", Int64.Type},
        {"ObservationRaw", Int64.Type},
        {"ObservationAccepted", Int64.Type},
        {"ObservationRejected", Int64.Type},
        {"DurationSeconds", type number},
        {"DataQualityStatus", type text},
        {"ReconciliationStatus", type text}
    }, "en-US")
in
    Typed
