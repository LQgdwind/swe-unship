FROM ghcr.io/evigbyen/sweeper-164-prediction@sha256:caf38f9a9c9b0ef4bfe6c3f2692c447e908661435d3b9542890b120d335d0d88
COPY original-checkout.tar.gz /tmp/original-checkout.tar.gz
RUN mkdir -p /sweflip-original && tar -xzf /tmp/original-checkout.tar.gz -C /sweflip-original && rm /tmp/original-checkout.tar.gz
COPY product-start.sh /sweflip-product-start.sh
ENTRYPOINT ["bash", "/sweflip-product-start.sh"]
