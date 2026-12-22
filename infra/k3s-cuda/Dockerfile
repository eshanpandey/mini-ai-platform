# syntax=docker/dockerfile:1.7-labs
# k3d node image with NVIDIA GPU support. Fill in the TODOs, then ask for review.
# Why: each k3d node is a container running its own containerd. Docker Desktop's
# toolkit gets the GPU into the node container; this image's toolkit gets it from
# the node into your pods.

ARG K3S_TAG=v1.35.5-k3s1
ARG CUDA_TAG=12.6.3-base-ubuntu24.04

# Stage 1: the official k3s image (Alpine-like, tiny, no apt).
FROM rancher/k3s:${K3S_TAG} AS k3s
# Stage 2: an Ubuntu CUDA base, because the NVIDIA toolkit has no Alpine package.
FROM nvcr.io/nvidia/cuda:${CUDA_TAG}

# TODO 1: install nvidia-container-toolkit from NVIDIA's apt repo.
#   Read: https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html
#   Question: why do we NOT run `nvidia-ctk runtime configure` here? (Hint: k3s docs, NVIDIA runtime auto-detection.)

RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates curl gnupg2 && \
    curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey \
        | gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg && \
    curl -s -L https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list \
        | sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' \
        > /etc/apt/sources.list.d/nvidia-container-toolkit.list && \
    apt-get update && \
    apt-get install -y nvidia-container-toolkit && \
    rm -rf /var/lib/apt/lists/*

# Use CDI mode: the runtime injects GPU devices/libs from /etc/cdi/nvidia.yaml,
# which the entrypoint generates at container start (driver is mounted at runtime).
RUN nvidia-ctk config --in-place --set nvidia-container-runtime.mode=cdi

# TODO 2: copy the k3s filesystem from stage 1 into this image.
#   Hint: COPY --from=k3s ... ; the k3d guide copies / and /bin separately. Why might copying /bin over Ubuntu's be risky?

ENV PATH="/var/lib/rancher/k3s/data/cni:$PATH:/bin/aux"
ENV CRI_CONFIG_FILE=/var/lib/rancher/k3s/agent/etc/crictl.yaml
VOLUME /var/lib/kubelet /var/lib/rancher/k3s /var/lib/cni /var/log
ENTRYPOINT ["/bin/k3s"]
CMD ["agent"]

COPY --from=k3s /bin /bin
COPY --from=k3s / / --exclude=/bin
# k3d replaces ENTRYPOINT with its own /bin/k3d-entrypoint.sh, which runs every
# /bin/k3d-entrypoint-*.sh hook before starting k3s. So the GPU setup is a hook.
COPY --chmod=755 entrypoint.sh /bin/k3d-entrypoint-gpu.sh
# TODO 3: set the same VOLUME, ENV (PATH, CRI_CONFIG_FILE) and ENTRYPOINT/CMD the k3s image uses.
#   Find them with: docker image inspect rancher/k3s:v1.35.5-k3s1
