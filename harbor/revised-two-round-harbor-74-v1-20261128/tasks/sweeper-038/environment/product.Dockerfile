FROM ghcr.io/evigbyen/sweeper-038-prediction@sha256:8f7a1b5dc0e0039f03f40b5b3c665817c7f178cedd8e6101b753c19d5aac3dfb
COPY original-checkout.tar.gz /tmp/original-checkout.tar.gz
RUN mkdir -p /sweflip-original && tar -xzf /tmp/original-checkout.tar.gz -C /sweflip-original && rm /tmp/original-checkout.tar.gz
COPY product-start.sh /sweflip-product-start.sh
ENTRYPOINT ["bash", "/sweflip-product-start.sh"]
