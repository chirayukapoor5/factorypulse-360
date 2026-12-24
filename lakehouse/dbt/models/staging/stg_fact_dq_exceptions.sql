select * from read_parquet('{{ var("factory_path") }}/FactDQExceptions/*.parquet')
