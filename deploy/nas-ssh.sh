#!/usr/bin/env bash
# NAS SSH 辅助：nas-ssh.sh "<user>" "<password>" "<command...>"
# 凭据仅在本机进程参数中使用，不写入任何文件；要求 NAS 已开启 SSH 密码登录。
set -euo pipefail
U="${1:?user}"; P="${2:?password}"; shift 2
exec /usr/bin/expect -f - "$U" "$P" "$@" <<'EOF'
set timeout 600
set u [lindex $argv 0]
set p [lindex $argv 1]
set cmd [lrange $argv 2 end]
spawn ssh -o StrictHostKeyChecking=accept-new -o PubkeyAuthentication=no -o PreferredAuthentications=password -o ServerAliveInterval=30 $u@192.168.5.88 {*}$cmd
expect {
    -re "(?i)password:" { send "$p\r"; exp_continue }
    -re "yes/no" { send "yes\r"; exp_continue }
    eof
}
catch wait result
exit [lindex $result 3]
EOF
