FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

RUN useradd --create-home --uid 10001 appuser

COPY --chown=appuser:appuser logtool.py sample.log sample_broken.log ./

USER appuser

CMD ["python3", "logtool.py", "sample.log"]
