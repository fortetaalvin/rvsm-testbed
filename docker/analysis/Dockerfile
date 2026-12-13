# Analysis image: the only place the report and figures are built for publication, so the
# numbers do not depend on whatever scipy or matplotlib the host happens to have.
FROM python:3.12.8-slim-bookworm
RUN pip install --no-cache-dir numpy==2.1.3 scipy==1.14.1 matplotlib==3.9.3 pyyaml==6.0.2
WORKDIR /repo
ENV PYTHONPATH=/repo MPLBACKEND=Agg MPLCONFIGDIR=/tmp
