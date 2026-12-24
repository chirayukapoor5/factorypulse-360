# Refresh and review in Power BI Desktop

Open [FactoryPlus-360.pbix](FactoryPlus-360.pbix) to view the cached local report. Run the pipeline to create a fresh handoff folder.

```bash
python -m src.run_pipeline
```

Set `DataRootPath` in Power Query to the absolute path of the generated `bi_handoff` folder, or set it to the checked-in `bi_handoff` directory to replay the reference baseline. Refresh in Power BI Desktop. Keep types and single-direction relationships as described in the [model relationship guide](model_relationships.md).

Use the date, line and shift slicers on the manufacturing pages. To verify a machine slice, filter on DimMachine in the Filters pane. Compare the factory, line, shift and machine results with matching rows in [kpi_reference.csv](kpi_reference.csv). Use the Data Quality page for run-wide rule counts and reconciliation status.

When building a separate model, use the [Power Query scripts](power_query/transformations.m) and [DAX measures](dax/measures.dax) as the editable source. Load reconciliation as a disconnected table. For files generated after V2, use `downtime_pareto.csv`. The legacy misspelling `downtime_parato.csv` has been retired.

The checked-in PBIX holds the 30-day V2 snapshot. To reproduce the native KPI comparison, paste `dax/verify_model.dax` into DAX Query View, run it, and compare the exported results to `kpi_reference.csv` by Scope and Entity. Both files report percentages in percentage points.
