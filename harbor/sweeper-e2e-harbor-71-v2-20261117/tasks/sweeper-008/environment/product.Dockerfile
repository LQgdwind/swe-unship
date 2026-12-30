FROM ghcr.io/evigbyen/sweeper-008-prediction@sha256:60add1617b11365d12f7b01f6d64e6e448dfa3380b60a94eb6b1873395e2f31c
COPY original-checkout.tar.gz /tmp/original-checkout.tar.gz
RUN mkdir -p /sweflip-original && tar -xzf /tmp/original-checkout.tar.gz -C /sweflip-original && rm /tmp/original-checkout.tar.gz
COPY product-start.sh /sweflip-product-start.sh
ENTRYPOINT ["bash", "/sweflip-product-start.sh"]
