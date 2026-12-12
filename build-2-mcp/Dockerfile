# MCP server over HTTP, for the Azure Container App ca-<org>-mcp-server-<env>.
# The app sets STORAGE_ACCOUNT, AZURE_CLIENT_ID (its managed identity), PUBLIC_BASE_URL, ENTRA_TENANT_ID, ENTRA_CLIENT_ID,
# DATA_FACTORY_ID, APP_ENV and (where usage analytics is on) AGENTCAT_PROJECT_ID.
FROM python:3.13-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# DuckDB's azure extension looks for CA certificates at the RHEL path; without this,
# every storage call fails with "Problem with the SSL CA cert".
RUN mkdir -p /etc/pki/tls/certs && ln -s /etc/ssl/certs/ca-certificates.crt /etc/pki/tls/certs/ca-bundle.crt

# Download the azure extension once here, so each start doesn't.
RUN python -c "import duckdb; duckdb.sql('INSTALL azure')"

COPY server.py sql_engine.py data_refresh.py usage_analytics.py ./
COPY content content

EXPOSE 8000
CMD ["fastmcp", "run", "server.py", "--transport", "http", "--host", "0.0.0.0", "--port", "8000"]
