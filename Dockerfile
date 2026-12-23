FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
COPY web web
COPY data/*.json data/
COPY run.py .
ENV HOST=0.0.0.0
ENV PORT=8000
ENV TWIGGY_DB=/app/state/twiggy.sqlite3
RUN mkdir -p /app/state && useradd --create-home twiggy && chown -R twiggy:twiggy /app/state
USER twiggy
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.getenv('PORT','8000')+'/health', timeout=4)"
CMD ["python","run.py"]
