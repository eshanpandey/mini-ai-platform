terraform {
  required_version = ">= 1.6"
  required_providers {
    helm = { source = "hashicorp/helm", version = "~> 3.0" }
  }
}

variable "cluster_name" { default = "ai" }
variable "node_image" { default = "k3s-cuda:v1.35.5" }

variable "nvidia_driver_dir" {
  description = <<-EOT
    NVIDIA folder name under C:\Windows\System32\DriverStore\FileRepository.
    It changes after a driver update. Find it with:
    Get-ChildItem C:\Windows\System32\DriverStore\FileRepository -Filter nvami.inf_amd64_*  (pick the newest)
  EOT
  default     = "nvami.inf_amd64_6c2ea99cbe00fc47"
}

# k3d has no provider, so Terraform only stores this resource's inputs.
# It never reads the real cluster: if you delete it with k3d by hand, Terraform won't notice.
resource "terraform_data" "cluster" {
  input = { name = var.cluster_name, image = var.node_image, driver_dir = var.nvidia_driver_dir }

  # Changing an input replaces the resource: destroy runs, then create runs.
  triggers_replace = [var.cluster_name, var.node_image, var.nvidia_driver_dir]

  # Why the extra volume: this Docker Desktop version mounts only some of the NVIDIA
  # driver files into containers. CUDA needs all of them (e.g. libnvdxgdmal.so.1), or it
  # fails with "named symbol not found". So we mount the whole driver folder ourselves.
  # k3d checks the source path exists on Windows and understands the "C:" drive prefix.
  # No quotes: Terraform runs this through cmd /C, which would pass them through literally.
  provisioner "local-exec" {
    command = "k3d cluster create ${self.input.name} --image ${self.input.image} --gpus all --volume C:/Windows/System32/DriverStore/FileRepository/${self.input.driver_dir}:/usr/lib/wsl/drivers/${self.input.driver_dir}:ro@server:0 --wait"
  }

  # Destroy-time provisioners may only use self, not variables. Why? Think about when they run.
  provisioner "local-exec" {
    when    = destroy
    command = "k3d cluster delete ${self.input.name}"
  }
}

# TODO (Eshan): the device plugin.
# 1. A `provider "helm"` block pointing at ~/.kube/config, context "k3d-${var.cluster_name}".
#    Helm provider v3 syntax: kubernetes = { config_path = "...", config_context = "..." }
# 2. A `helm_release "nvidia_device_plugin"`:
#    repository https://nvidia.github.io/k8s-device-plugin, chart nvidia-device-plugin,
#    version 0.20.2, namespace kube-system, depends_on the cluster,
#    and set runtimeClassName = "nvidia" (use the `set = [{ name = ..., value = ... }]` list).

provider "helm" {
  kubernetes = {
    config_path    = "~/.kube/config"
    config_context = "k3d-${var.cluster_name}"
  }
}

# The chart only schedules on nodes labelled as having an NVIDIA GPU. Normally Node Feature
# Discovery (NFD) or GPU Feature Discovery sets these labels; on a one-node lab we set it ourselves.
resource "terraform_data" "gpu_label" {
  input = "k3d-${var.cluster_name}-server-0"
  # Re-label whenever the cluster is replaced; otherwise Terraform thinks the label still exists.
  triggers_replace = [terraform_data.cluster.id]
  provisioner "local-exec" {
    command = "kubectl --context k3d-${var.cluster_name} label node ${self.input} nvidia.com/gpu.present=true --overwrite"
  }
  depends_on = [terraform_data.cluster]
}

# The device plugin is a DaemonSet: one pod per node that finds GPUs via NVML
# and advertises them to kubelet as the extended resource nvidia.com/gpu.
resource "helm_release" "nvidia_device_plugin" {
  name             = "nvidia-device-plugin"
  repository       = "https://nvidia.github.io/k8s-device-plugin"
  chart            = "nvidia-device-plugin"
  version          = "0.20.2"
  namespace        = "nvidia-device-plugin"
  create_namespace = true

  # k3s created RuntimeClass "nvidia"; without it the plugin pod runs under plain runc and sees no GPU.
  set = [{ name = "runtimeClassName", value = "nvidia" }]

  depends_on = [terraform_data.gpu_label]
}
