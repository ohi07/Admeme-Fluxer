FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -u 10001 -m admeme && mkdir data && chown admeme data
COPY bot.py gateway.py database.py community.py staff.py ./
USER admeme
CMD ["python","bot.py"]
