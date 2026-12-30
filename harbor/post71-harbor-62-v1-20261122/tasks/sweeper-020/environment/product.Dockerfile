FROM ghcr.io/evigbyen/sweeper-020-prediction@sha256:e355d5d11f7387aa919e2cc9fff9ce2fc10116cdd865b445279741672252024c
COPY original-checkout.tar.gz /tmp/original-checkout.tar.gz
RUN mkdir -p /sweflip-original && tar -xzf /tmp/original-checkout.tar.gz -C /sweflip-original && rm /tmp/original-checkout.tar.gz
COPY product-start.sh /sweflip-product-start.sh
ENTRYPOINT ["bash", "/sweflip-product-start.sh"]
