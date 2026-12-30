FROM ghcr.io/evigbyen/sweeper-105-prediction@sha256:fe1e9976336290ce39b1de0f4234b678fba37f61bd4f51d622ceb1016c2bd6ea
COPY original-checkout.tar.gz /tmp/original-checkout.tar.gz
RUN mkdir -p /sweflip-original && tar -xzf /tmp/original-checkout.tar.gz -C /sweflip-original && rm /tmp/original-checkout.tar.gz
COPY product-start.sh /sweflip-product-start.sh
ENTRYPOINT ["bash", "/sweflip-product-start.sh"]
