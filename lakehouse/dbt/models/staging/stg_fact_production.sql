select * from read_parquet('{{ var("factory_path") }}/FactProduction/*.parquet')
