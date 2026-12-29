FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN python sample_data/generate_sample_docs.py && python -m app.eval.run_eval

EXPOSE 8000 8001

CMD ["uvicorn", "app.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
