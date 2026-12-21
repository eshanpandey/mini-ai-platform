#!/bin/sh
# Wrapper entrypoint for the k3d GPU node image.
# Why a wrapper: on Docker Desktop (WSL2) the GPU driver libs and libdxcore.so are
# mounted into the container at start, so CDI specs can only be generated now,
# not at image build time. Every GPU step fails open: a CPU-only node still boots.
set -u

CDI_SPEC=/etc/cdi/nvidia.yaml
DXCORE=/usr/lib/x86_64-linux-gnu/libdxcore.so

# Only attempt GPU setup if a GPU device is visible (WSL2: /dev/dxg, native: /dev/nvidia0).
if [ -e /dev/dxg ] || [ -e /dev/nvidia0 ]; then
    # 1. Refresh the linker cache so the freshly mounted WSL driver libs are found.
    #    ldconfig warns "is not a symbolic link" for mounted libs; harmless, so ignore it.
    ldconfig >/dev/null 2>&1 || true

    # 2. Generate the CDI spec describing the GPU devices and libs for containerd.
    mkdir -p /etc/cdi
    if nvidia-ctk cdi generate --output="$CDI_SPEC" >/dev/null 2>&1; then
        # 3. The generated spec omits libdxcore.so on WSL2, but NVML needs it
        #    (otherwise the device plugin fails with "nvml init failed: Not Supported").
        #    Insert a bind mount right after the first 4-space "    mounts:" line.
        if [ -f "$DXCORE" ] && ! grep -q 'libdxcore.so' "$CDI_SPEC"; then
            tmp="${CDI_SPEC}.tmp"
            awk '
                { print }
                !done && $0 == "    mounts:" {
                    print "        - hostPath: /usr/lib/x86_64-linux-gnu/libdxcore.so"
                    print "          containerPath: /usr/lib/x86_64-linux-gnu/libdxcore.so"
                    print "          options: [ro, nosuid, nodev, bind]"
                    done = 1
                }
            ' "$CDI_SPEC" > "$tmp" && mv "$tmp" "$CDI_SPEC" || rm -f "$tmp"
        fi
    else
        echo "k3s-gpu-entrypoint: nvidia-ctk cdi generate failed; continuing without CDI spec" >&2
    fi
fi

# Hand over to k3s (PID 1) with the original arguments (default: "agent").
exec /bin/k3s "$@"
