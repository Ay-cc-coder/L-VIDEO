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

# 把 /dev/dri 对应的 video / render 组加到运行用户，随后用 gosu 降权。
for gid in "$VIDEO_GID" "$RENDER_GID"; do
    [ -n "$gid" ] || continue
    if getent group "$gid" >/dev/null; then
        group_name="$(getent group "$gid" | cut -d: -f1)"
    else
        group_name="gpu${gid}"
        groupadd -g "$gid" "$group_name" || true
    fi
    usermod -aG "$group_name" "$RUN_USER" >/dev/null 2>&1 || true
done

mkdir -p /config
chown -R "$PUID:$PGID" /config /app

exec gosu "$PUID:$PGID" "$@"
