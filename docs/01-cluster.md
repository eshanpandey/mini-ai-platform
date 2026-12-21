# Part 1: a GPU Kubernetes cluster on your laptop

## The path a GPU takes (learn this first)
1. **Windows NVIDIA driver** (yours: 621.40). WSL2 has no Linux driver of its own; it reaches the Windows driver through `/dev/dxg` and `libcuda` stubs mounted into WSL.
2. **NVIDIA Container Toolkit**: a hook that runc calls when a container starts. It mounts the driver libraries and device files into the container. Docker Desktop ships this, which is why `docker run --gpus all` works.
3. **k3d** runs each Kubernetes node as a Docker container. So the node container needs `--gpus`, and k3s inside it needs its containerd configured with the `nvidia` runtime. The default k3s image has no toolkit, so you build a small custom image.
4. **RuntimeClass `nvidia`** tells kubelet which containerd runtime handler to use for a pod.
5. **NVIDIA device plugin** (a DaemonSet) counts GPUs and advertises `nvidia.com/gpu: 1` on the node via the kubelet device plugin gRPC API. The scheduler then treats it as an integer extended resource: no fractions, no overcommit. Sharing needs time-slicing (config in the plugin) or MIG (datacenter GPUs only).

Interview question to be able to answer: "A pod requests `nvidia.com/gpu: 1` and stays Pending. Walk me through how you debug it." (Hint: node allocatable, plugin logs, RuntimeClass, toolkit inside the node.)

## Your steps
Run these yourself and post what you see. Check latest versions on each project's releases page rather than trusting pins.

1. Start Docker Desktop, then prove the GPU reaches a container:
   `docker run --rm --gpus all nvidia/cuda:12.6.3-base-ubuntu24.04 nvidia-smi`
2. Install tools: `winget install k3d.k3d Hashicorp.Terraform Helm.Helm`
3. Read: k3d docs "Running CUDA workloads", and the NVIDIA k8s-device-plugin README (sections: prerequisites, time-slicing).
4. Write `infra/k3s-cuda/Dockerfile`: base on `rancher/k3s:<version>`, copy in the NVIDIA container toolkit binaries from an `nvidia/cuda` stage. (Try it, then I review.)
5. Write `infra/terraform/main.tf`: a `terraform_data` resource with `local-exec` create/destroy provisioners that run `k3d cluster create ai --image <your image> --gpus all` and `k3d cluster delete ai`. Then a `helm_release` for the device plugin, and a `kubernetes_manifest` for the RuntimeClass. Ask yourself: what goes in Terraform state here, and why is local-exec a weak spot?
6. Test pod: request `nvidia.com/gpu: 1`, `runtimeClassName: nvidia`, run `nvidia-smi`.

Done when `kubectl describe node` shows `nvidia.com/gpu: 1` allocatable and the test pod prints your 1650 Ti.

## Status 2026-12-21 (resume here)
- Working by hand: node image, Terraform cluster, GPU node label, device plugin via Helm, test pod printed the 1650 Ti.
- WSL2 fix needed: NVML "Not Supported" until the node used CDI mode with a generated `/etc/cdi/nvidia.yaml` plus a `libdxcore.so` mount.
- Open bug: `infra/k3s-cuda/entrypoint.sh` never runs, because k3d replaces the image ENTRYPOINT with `/bin/k3d-entrypoint.sh`. Fix: install the script as `/bin/k3d-entrypoint-gpu.sh` (k3d runs `/bin/k3d-entrypoint-*.sh` hooks before k3s) and drop the `exec /bin/k3s`. Then `terraform apply` and check `nvidia.com/gpu: 1` from scratch.
- Cluster destroyed with `terraform destroy`. Image `k3s-cuda:v1.35.5` kept.
