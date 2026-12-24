FROM python:3.12.10-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 \
    JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64 \
    FP_DELTA_JARS=/opt/delta/delta-spark.jar,/opt/delta/delta-storage.jar \
    FP_PYTHON=/usr/local/bin/python FP_DBT_CLI=/opt/dbt/bin/dbt \
    AIRFLOW_HOME=/state/airflow AIRFLOW__CORE__DAGS_FOLDER=/app/dags \
    AIRFLOW__CORE__LOAD_EXAMPLES=false AIRFLOW__CORE__EXECUTOR=LocalExecutor AIRFLOW__CORE__PARALLELISM=2 \
    FP_ROOT=/state/lakehouse PYTHONPATH=/app SPARK_LOCAL_IP=127.0.0.1
RUN apt-get update && apt-get install -y --no-install-recommends openjdk-17-jre-headless curl procps \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /opt/delta \
    && curl -fsSL --retry 3 https://repo.maven.apache.org/maven2/io/delta/delta-spark_2.12/3.3.2/delta-spark_2.12-3.3.2.jar -o /opt/delta/delta-spark.jar \
    && curl -fsSL --retry 3 https://repo.maven.apache.org/maven2/io/delta/delta-storage/3.3.2/delta-storage-3.3.2.jar -o /opt/delta/delta-storage.jar
WORKDIR /app
COPY requirements.txt /tmp/v2.txt
COPY lakehouse/requirements.txt /tmp/v3.txt
RUN python -m pip install -r /tmp/v2.txt -r /tmp/v3.txt
# V2 pins dateutil 4. dbt and Airflow run in separate dependency environments.
COPY lakehouse/requirements-dbt.txt /tmp/dbt.txt
RUN python -m venv /opt/dbt && /opt/dbt/bin/pip install -r /tmp/dbt.txt
RUN python -m venv /opt/airflow \
    && /opt/airflow/bin/pip install apache-airflow==3.1.8 \
        --constraint https://raw.githubusercontent.com/apache/airflow/constraints-3.1.8/constraints-3.12.txt
COPY . /app
RUN useradd --create-home --uid 10001 factorypulse && mkdir -p /state && chown -R factorypulse:factorypulse /state
ENV HOME=/home/factorypulse PATH=$PATH:/opt/airflow/bin
USER factorypulse
CMD ["/usr/local/bin/python", "-m", "lakehouse", "run"]
