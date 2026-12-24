# Validation report

| Measure | Count |
| --- | ---: |
| Injected fault events | 120 |
| Source records affected by injections | 140 |
| Expected record/rule/field labels | 140 |
| Events with every label matched | 120 |
| Detected rule violations | 140 |
| Unique quarantined records | 140 |
| Raw fact records after injection | 10,100 |
| Accepted fact records | 9,960 |

Raw fact records equal accepted plus unique quarantined records for every source table.
The external AI4I benchmark enters through a separate loader.

| Fact | Raw | Accepted | Quarantined | Violations |
| --- | ---: | ---: | ---: | ---: |
| FactProduction | 1441 | 1416 | 25 | 25 |
| FactDowntime | 1444 | 1416 | 28 | 28 |
| FactQuality | 1444 | 1430 | 14 | 14 |
| FactEnergy | 1441 | 1423 | 18 | 18 |
| FactSensor | 4330 | 4275 | 55 | 55 |

## Injection-label agreement

Precision **100.00%**, recall **100.00%**, F1 **100.00%**.

Labels match on physical source record, rule and field. A duplicate-key event labels the copy and original because both violate uniqueness. Matched, unlabelled and missed detections are relative to the injection manifest. A valid secondary finding can be unlabelled, so this is a measure of agreement with injected labels. N/A denotes an undefined ratio.

| Rule | Expected | Detected | Matched | Unlabelled | Missed | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| DowntimeInconsistency | 2 | 2 | 2 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| DuplicatePrimaryKey | 40 | 40 | 40 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| InvalidCategory | 8 | 8 | 8 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| InvalidKPIRange | 3 | 3 | 3 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| InvalidTimestamp | 22 | 22 | 22 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| NegativeDowntime | 3 | 3 | 3 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| NegativeValue | 7 | 7 | 7 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| NullEnergyReading | 3 | 3 | 3 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| NullPrimaryKey | 25 | 25 | 25 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| OrphanForeignKey | 22 | 22 | 22 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| UnitSumMismatch | 5 | 5 | 5 | 0 | 0 | 100.00% | 100.00% | 100.00% |
