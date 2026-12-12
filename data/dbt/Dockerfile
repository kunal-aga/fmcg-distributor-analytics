# dbt build as a one-shot job (Azure Container Apps Job caj-<org>-dbt-<env>).
# The job sets DBT_TARGET, STORAGE_ACCOUNT and AZURE_CLIENT_ID (its managed identity).
FROM python:3.13-slim

RUN pip install --no-cache-dir dbt==2.0.9

# DuckDB's azure extension looks for CA certificates at the RHEL path; without this,
# every storage call fails with "Problem with the SSL CA cert".
RUN mkdir -p /etc/pki/tls/certs && ln -s /etc/ssl/certs/ca-certificates.crt /etc/pki/tls/certs/ca-bundle.crt

WORKDIR /app
COPY . .

# Fusion downloads its DuckDB driver and DuckDB the azure extension on first connect;
# do it once here so job runs don't. The account name is only a placeholder.
RUN STORAGE_ACCOUNT=warmup dbt debug --profiles-dir .

ENTRYPOINT ["dbt", "build", "--profiles-dir", "."]
