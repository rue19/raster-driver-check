FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
      build-essential autoconf pkg-config ca-certificates file binutils \
      libavahi-client-dev libgnutls28-dev zlib1g-dev libsystemd-dev \
      cups cups-filters ghostscript poppler-utils \
      printer-driver-gutenprint printer-driver-escpr printer-driver-hpcups \
      printer-driver-splix printer-driver-brlaser printer-driver-ptouch \
      printer-driver-c2esp printer-driver-min12xxw printer-driver-m2300w \
      printer-driver-cjet printer-driver-sag-gdi printer-driver-pnm2ppa \
      printer-driver-dymo printer-driver-fujixerox printer-driver-pxljr \
      printer-driver-foo2zjs printer-driver-indexbraille printer-driver-oki \
    && rm -rf /var/lib/apt/lists/*
RUN apt-get update && apt-get install -y --no-install-recommends python3 && rm -rf /var/lib/apt/lists/*
RUN apt-get update && apt-get install -y --no-install-recommends cups-ppdc && rm -rf /var/lib/apt/lists/*
RUN apt-get update && apt-get install -y --no-install-recommends libcups2-dev && rm -rf /var/lib/apt/lists/*
RUN apt-get update && apt-get install -y --no-install-recommends ltrace && rm -rf /var/lib/apt/lists/*
