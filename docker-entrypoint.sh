#!/bin/sh
set -eu

PUID="${PUID:-1000}"
PGID="${PGID:-1000}"
VIDEO_GID="${VIDEO_GID:-}"
RENDER_GID="${RENDER_GID:-}"

# 已经以非 root 身份启动时，不再尝试修改用户/组。
if [ "$(id -u)" != "0" ]; then
    exec "$@"
fi

if ! getent group "$PGID" >/dev/null; then
    groupadd -g "$PGID" lvideo
fi
if ! getent passwd "$PUID" >/dev/null; then
    useradd -u "$PUID" -g "$PGID" -M -s /usr/sbin/nologin lvideo
fi

RUN_USER="$(getent passwd "$PUID" | cut -d: -f1)"

PRIMARY_GROUP="$(getent group "$PGID" | cut -d: -f1)"
if [ -n "$PRIMARY_GROUP" ] && [ "$(id -g "$RUN_USER")" != "$PGID" ]; then
    usermod -g "$PRIMARY_GROUP" "$RUN_USER" >/dev/null 2>&1 || true
fi

add_group_gid() {
    gid="${1:-}"
    case "$gid" in
        ''|*[!0-9]*|0) return 0 ;;
    esac
    if getent group "$gid" >/dev/null; then
        group_name="$(getent group "$gid" | cut -d: -f1)"
    else
        group_name="gpu${gid}"
        groupadd -g "$gid" "$group_name" || true
    fi
    if ! usermod -aG "$group_name" "$RUN_USER" >/dev/null 2>&1; then
        echo "L-VIDEO: 无法将 ${RUN_USER} 加入组 ${group_name}（GID ${gid}）" >&2
    fi
}

# 显式配置的 video/render GID 作为兜底；同时自动读取设备节点所属组，
# 这样宿主机换了 GPU 或组 GID 时不需要手动同步 .env。
add_group_gid "$VIDEO_GID"
add_group_gid "$RENDER_GID"
for node in /dev/dri/* /dev/nvidia* /dev/nvidia-caps/*; do
    [ -c "$node" ] || continue
    add_group_gid "$(stat -c '%g' "$node" 2>/dev/null || true)"
done

# FNOS 驱动创建的 NVIDIA 设备节点在不同版本里权限不完全一致；容器内放宽权限，
# 避免手工模式因为节点为 root-only 而检测失败。
for node in /dev/nvidiactl /dev/nvidia0 /dev/nvidia-uvm /dev/nvidia-uvm-tools /dev/nvidia-modeset; do
    [ -c "$node" ] || continue
    chmod 666 "$node" 2>/dev/null || true
done
for node in /dev/nvidia-caps/*; do
    [ -c "$node" ] || continue
    chmod 666 "$node" 2>/dev/null || true
done

# Docker 的 --device 映射会在容器 /dev tmpfs 内创建设备节点；如果 Intel/AMD
# 的 renderD* 在容器内仍归 root 所有，以 PUID 运行的进程会无法打开 VAAPI。
# 在容器内放宽权限，不影响宿主机设备节点。
for node in /dev/dri/renderD* /dev/dri/card*; do
    [ -c "$node" ] || continue
    chmod 666 "$node" 2>/dev/null || true
done

# FNOS 应用商店的 NVIDIA 驱动把用户态库安装在宿主机 /usr/lib/x86_64-linux-gnu，
# 而应用目录 /vol2/@appcenter/Nvidia-Driver-580 里只是 .run 安装器。使用手动 N 卡模式
# （docker-compose.fnos-nvidia.yml）时，把宿主机 libcuda / libnvcuvid / libnvidia-encode
# 等驱动库复制到容器内并加入 ldconfig，不依赖 nvidia-container-toolkit 的 libnvidia-ml 检查。
install_host_nvidia_libs() {
    [ -d /host-nvidia-libs ] || return 0
    # 如果同时启用了 NVIDIA Container Toolkit（gpus: all），容器运行时已经把
    # 匹配宿主驱动的 libcuda / libnvcuvid / libnvidia-encode 注入到默认库目录。
    # 此时再复制 /host-nvidia-libs 只会产生重复驱动库，跳过手动复制。
    if ls /usr/lib/x86_64-linux-gnu/libcuda.so.* >/dev/null 2>&1 \
        || ls /usr/local/nvidia/lib64/libcuda.so.* >/dev/null 2>&1 \
        || ls /usr/local/nvidia/lib/libcuda.so.* >/dev/null 2>&1; then
        echo "L-VIDEO: 已检测到容器运行时注入的 NVIDIA 驱动库，跳过 /host-nvidia-libs"
        return 0
    fi
    dest=/opt/nvidia-host-libs
    rm -rf "$dest"
    mkdir -p "$dest"

    for source in \
        /host-nvidia-libs/libcuda.so* \
        /host-nvidia-libs/libnvcuvid.so* \
        /host-nvidia-libs/libcudadebugger.so* \
        /host-nvidia-libs/libnvptx*.so* \
        /host-nvidia-libs/libnvidia*.so*; do
        [ -e "$source" ] || continue
        name="$(basename "$source")"
        case "$name" in
            libnvidia-container*) continue ;;
        esac
        cp -a "$source" "$dest/" 2>/dev/null || true
    done

    if [ -e "$dest/libcuda.so.1" ] && [ -e "$dest/libnvidia-encode.so.1" ]; then
        chmod -R a+rX "$dest" 2>/dev/null || true
        printf '%s\n' "$dest" > /etc/ld.so.conf.d/lvideo-nvidia-host.conf
        ldconfig 2>/dev/null || true
        echo "L-VIDEO: 已载入宿主机 NVIDIA 驱动库（${dest}）"
    else
        echo "L-VIDEO: /host-nvidia-libs 已挂载，但没有找到 libcuda.so.1 / libnvidia-encode.so.1" >&2
    fi
}

install_host_nvidia_libs

mkdir -p /config
chown -R "$PUID:$PGID" /config /app

# 动漫/漫画目标目录与影视库分开；父目录 /media 是同一个挂载，硬链接才能成功。
if [ -d /media ]; then
    mkdir -p /media/cartoon /media/comics 2>/dev/null || true
    chown "$PUID:$PGID" /media/cartoon /media/comics 2>/dev/null || true
fi

echo "L-VIDEO: 运行用户 ${RUN_USER} (${PUID}:${PGID})，附加组 $(id -G "$RUN_USER")"
# 注意：gosu 使用显式 UID:GID 时不会加载 /etc/group 里的附加组；
# 必须传用户名，video/render 等设备组才会进入进程。
exec gosu "$RUN_USER" "$@"
