FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /srv/app

# Install the basic tool for pulling the RDS CA certificate
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY components/app/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY . ./

# Pre-create and solidify the SQLite database into the image (only create tables, no repeated execution)
ENV DATABASE_URL=sqlite:///./data/app.db
ENV CREATE_TABLES=true
RUN python - << 'PY'
from components.app.core.db import init_db
init_db()
print('Seeded SQLite schema into data/app.db')
PY

# By default, no tables are automatically created during runtime; instead, the built-in database of the image is used
ENV CREATE_TABLES=false

# Place the AWS RDS CA certificate (for unified use by all machines)
RUN mkdir -p /etc/ssl/certs/aws-rds \
    && curl -fsSL https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem -o /etc/ssl/certs/aws-rds/global-bundle.pem

EXPOSE 8000

CMD ["python", "-m", "uvicorn", "components.app.main:app", "--host", "0.0.0.0", "--port", "8000"]


