FROM python:3.11-slim

RUN apt-get update && \
    apt-get install -y --no-install-recommends \
    gcc g++ make git && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

RUN HF_HOME=/tmp/huggingface-cache python -c "from transformers import AutoTokenizer, AutoModelForSeq2SeqLM; \
    AutoTokenizer.from_pretrained('bigscience/mt0-base'); \
    AutoModelForSeq2SeqLM.from_pretrained('bigscience/mt0-base')"

COPY . .

ENV HF_HOME=/tmp/huggingface-cache
ENV PYTHONUNBUFFERED=1

EXPOSE 7860

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "7860"]