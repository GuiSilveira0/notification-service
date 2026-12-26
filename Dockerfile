FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN useradd --create-home appuser
USER appuser

EXPOSE 8000

# Padrão: a API. Os workers sobrescrevem o comando (python -m workers.worker <canal>).
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
