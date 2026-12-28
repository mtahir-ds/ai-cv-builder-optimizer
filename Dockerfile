# Small official Python image; same Python version as development
FROM python:3.12-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1

# install dependencies first: Docker reuses this layer until requirements.txt changes
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app app
COPY frontend frontend
COPY run.py .

# never run a web server as root
RUN useradd --create-home appuser
USER appuser

# listen on all interfaces; the host sets PORT
ENV HOST=0.0.0.0 PORT=8000
EXPOSE 8000
CMD ["python", "run.py"]
