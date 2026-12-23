FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt duckdb "psycopg[binary]"
COPY *.py *.json template.html ./
COPY sql ./sql
CMD ["sh","-ec","python pipeline.py && python verify.py && python advanced.py"]
