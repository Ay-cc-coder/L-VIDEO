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

mkdir -p /config
chown -R "$PUID:$PGID" /config /app

echo "L-VIDEO: 运行用户 ${RUN_USER} (${PUID}:${PGID})，附加组 $(id -G "$RUN_USER")"
# 注意：gosu 使用显式 UID:GID 时不会加载 /etc/group 里的附加组；
# 必须传用户名，video/render 等设备组才会进入进程。
exec gosu "$RUN_USER" "$@"
