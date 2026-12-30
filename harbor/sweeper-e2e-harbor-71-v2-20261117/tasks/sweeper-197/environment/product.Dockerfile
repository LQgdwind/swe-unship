FROM ghcr.io/evigbyen/sweeper-197-prediction@sha256:a2944f48c4d3ca8dee12b75210efac7c8dd3dbb95ea31d6b1bffc5ed268ccfef
COPY original-checkout.tar.gz /tmp/original-checkout.tar.gz
RUN mkdir -p /sweflip-original && tar -xzf /tmp/original-checkout.tar.gz -C /sweflip-original && rm /tmp/original-checkout.tar.gz
COPY product-start.sh /sweflip-product-start.sh
ENTRYPOINT ["bash", "/sweflip-product-start.sh"]
