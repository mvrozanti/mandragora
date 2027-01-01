FROM node:22-alpine AS openpgp
WORKDIR /w
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt ./
RUN pip install -r requirements.txt

# The library keeps its package.json so that the image scan can name its version.
COPY --from=openpgp /w/node_modules/openpgp/package.json node_modules/openpgp/
COPY --from=openpgp /w/node_modules/openpgp/dist/openpgp.min.js node_modules/openpgp/dist/
COPY *.py ./
COPY pages ./pages
COPY static ./static

EXPOSE 8080
# No access log: the page promises senders that only the message, its size and its time are kept.
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080", "--no-access-log"]
