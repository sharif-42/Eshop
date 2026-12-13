FROM python:3.12
ENV PYTHONUNBUFFERED 1
# Tolerate slow/flaky connections to PyPI (default timeout is 15s, 5 retries)
ENV PIP_DEFAULT_TIMEOUT=120 \
    PIP_RETRIES=10

RUN mkdir /app
WORKDIR /app

# install dependencies
RUN pip install --upgrade pip
COPY ./requirements /requirements
RUN pip install -r /requirements/local.txt

# copy entrypoint.sh
COPY ./compose/local/django/entrypoint.sh /entrypoint
RUN sed -i 's/\r//' /entrypoint
RUN chmod +x /entrypoint

COPY ./compose/local/django/start.sh /start
RUN sed -i 's/\r//' /start
RUN chmod +x /start

COPY . /app/

# run entrypoint.sh
ENTRYPOINT ["/entrypoint"]
