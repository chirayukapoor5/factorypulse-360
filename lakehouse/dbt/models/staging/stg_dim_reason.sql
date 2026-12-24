select * from read_parquet('{{ var("factory_path") }}/DimReason/*.parquet')
