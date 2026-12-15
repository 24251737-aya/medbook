# MedBook — Docker образы (курстың 6-7 тапсырмаларындағыдай)
#   docker build -t medbook .
#   docker run -p 5050:5050 medbook      ->  http://localhost:5050
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV HOST=0.0.0.0 PORT=5050
EXPOSE 5050
CMD ["python", "app.py"]
