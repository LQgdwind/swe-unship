FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends openssh-client ca-certificates bash && rm -rf /var/lib/apt/lists/*
WORKDIR /tests
