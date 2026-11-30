FROM python:3.13-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends iproute2 iputils-ping traceroute && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV NETPULSE_UI_BIND=0.0.0.0
EXPOSE 8766
CMD ["python","run.py"]
