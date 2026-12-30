FROM docker.io/hyd2apse/swe-milestone__apache_dubbo_dubbo-3.3.3_dubbo-3.3.6__m025@sha256:81b9f1a6835a15ebc7828d445ece5162be23f52220667e060190a6ca5998cbd5
ARG HTTP_PROXY=""
ARG HTTPS_PROXY=""
RUN env ${HTTP_PROXY:+http_proxy=$HTTP_PROXY HTTP_PROXY=$HTTP_PROXY} ${HTTPS_PROXY:+https_proxy=$HTTPS_PROXY HTTPS_PROXY=$HTTPS_PROXY} sh -c 'find /etc/apt -type f \( -name '"'"'*.list'"'"' -o -name '"'"'*.sources'"'"' \) -exec sed -i '"'"'s|http://archive.ubuntu.com/|https://archive.ubuntu.com/|g;s|http://security.ubuntu.com/|https://security.ubuntu.com/|g;s|http://deb.debian.org/|https://deb.debian.org/|g;s|http://security.debian.org/|https://security.debian.org/|g'"'"' {} + && apt-get update && apt-get install -y --no-install-recommends python3 && rm -rf /var/lib/apt/lists/*'
COPY payload /opt/sweflip
RUN ln -s /opt/sweflip /payload && python3 /opt/sweflip/bake.py
RUN rm -f /usr/local/bin/apply_patches.sh
