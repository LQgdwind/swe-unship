FROM ghcr.io/evigbyen/sweeper-198-prediction@sha256:b885951011717c5f6ab965b4f0560e06e162cfa4413672df14456bad4dbad6ee
COPY original-checkout.tar.gz /tmp/original-checkout.tar.gz
RUN mkdir -p /sweflip-original && tar -xzf /tmp/original-checkout.tar.gz -C /sweflip-original && rm /tmp/original-checkout.tar.gz
COPY product-start.sh /sweflip-product-start.sh
ENTRYPOINT ["bash", "/sweflip-product-start.sh"]
