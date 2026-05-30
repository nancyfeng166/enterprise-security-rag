# Linux 安全配置基线

## 1. 账号与认证安全

### 1.1 密码复杂度策略

Linux 系统通过 PAM（Pluggable Authentication Modules）实现密码复杂度控制。推荐使用 `pam_pwquality.so` 模块进行配置。

**配置文件：** `/etc/security/pwquality.conf`

```ini
# 最小密码长度
minlen = 8
# 至少包含1个大写字母
ucredit = -1
# 至少包含1个小写字母
lcredit = -1
# 至少包含1个数字
dcredit = -1
# 至少包含1个特殊字符
ocredit = -1
# 最大连续相同字符数
maxrepeat = 3
# 密码不能包含用户名
usercheck = 1
# 新密码与旧密码最少不同字符数
difok = 5
# 密码复杂度要求生效
enforce_for_root
```

### 1.2 登录失败锁定策略

通过 `pam_faillock.so` 模块配置账户锁定策略，防止暴力破解。

**配置文件：** `/etc/pam.d/system-auth` 和 `/etc/pam.d/password-auth`

```bash
# 在 auth 部分添加
auth        required      pam_faillock.so preauth audit silent deny=5 unlock_time=900
auth        [default=die] pam_faillock.so authfail audit deny=5 unlock_time=900

# 在 account 部分添加
account     required      pam_faillock.so
```

参数说明：
- `deny=5`：连续 5 次登录失败后锁定账户
- `unlock_time=900`：锁定时间 900 秒（15 分钟）
- `audit`：记录审计日志

### 1.3 Root 远程登录限制

禁止 root 用户通过 SSH 直接远程登录，管理员应使用普通用户登录后通过 `su` 或 `sudo` 提权。

```bash
# 确保 /etc/securetty 中不包含 pts/0-pts/1023 等远程终端
# 修改 /etc/ssh/sshd_config
PermitRootLogin no
```

## 2. SSH 安全配置

SSH 是 Linux 系统远程管理的核心通道，其安全配置至关重要。

**配置文件：** `/etc/ssh/sshd_config`

```ini
# 禁止 root 直接登录
PermitRootLogin no

# 修改默认端口（避免自动化扫描攻击）
Port 2222

# 仅使用 SSH 协议版本 2
Protocol 2

# 启用密钥认证，禁用密码认证
PubkeyAuthentication yes
PasswordAuthentication no

# 禁用空密码登录
PermitEmptyPasswords no

# 设置最大认证尝试次数
MaxAuthTries 3

# 设置最大会话数
MaxSessions 10

# 允许的用户列表（白名单）
AllowUsers alice bob charlie

# 空闲超时退出（单位秒）
ClientAliveInterval 300
ClientAliveCountMax 2

# 禁用主机名解析（提高响应速度）
UseDNS no

# 允许的密钥交换算法
KexAlgorithms curve25519-sha256,diffie-hellman-group-exchange-sha256

# 允许的加密算法
Ciphers aes256-gcm@openssh.com,aes128-gcm@openssh.com

# 允许的 MAC 算法
MACs hmac-sha2-512,etm@openssh.com,hmac-sha2-256,etm@openssh.com
```

## 3. 文件系统安全

### 3.1 关键目录与文件权限

```bash
# 密码文件：仅 root 可读写
chmod 600 /etc/shadow
chmod 600 /etc/gshadow
chmod 644 /etc/passwd
chmod 644 /etc/group
chmod 600 /etc/ssh/sshd_config
chmod 600 /etc/ssh/*_key
chmod 644 /etc/ssh/*_key.pub

# 日志目录权限
chmod 750 /var/log
chmod 640 /var/log/messages
chmod 640 /var/log/secure
```

### 3.2 Umask 设置

默认 umask 设置为 027，确保新建文件和目录具有最小权限：

```bash
# 在 /etc/profile 或 /etc/bashrc 中设置
umask 027

# 对应权限：
# 文件默认：644（rw-r--r--） → 实际：640（rw-r-----）
# 目录默认：755（rwxr-xr-x） → 实际：750（rwxr-x---）
```

### 3.3 SUID/SGID 文件管理

SUID/SGID 权限可能被利用进行权限提升攻击。应定期扫描并移除不必要的 SUID/SGID 文件。

```bash
# 查找所有 SUID 文件
find / -perm -4000 -type f 2>/dev/null

# 查找所有 SGID 文件
find / -perm -2000 -type f 2>/dev/null

# 查找无主文件
find / -nouser -o -nogroup -type f 2>/dev/null

# 移除不必要的 SUID/SGID 权限（以 ping 为例）
chmod u-s /usr/bin/ping
chmod g-s /usr/bin/wall
```

建议保留的最小 SUID/SGID 文件列表：
- `/usr/bin/su`、`/usr/bin/sudo`、`/usr/bin/passwd`、`/bin/mount`、`/bin/umount`

## 4. 网络与防火墙

### 4.1 Firewalld 配置（CentOS/RHEL 7+）

```bash
# 启用 firewalld
systemctl enable firewalld --now

# 查看默认区域
firewall-cmd --get-default-zone

# 仅开放必要端口
firewall-cmd --permanent --add-port=2222/tcp    # SSH（已修改端口）
firewall-cmd --permanent --add-port=80/tcp      # HTTP
firewall-cmd --permanent --add-port=443/tcp     # HTTPS

# 移除默认开放的服务
firewall-cmd --permanent --remove-service=dhcpv6-client
firewall-cmd --permanent --remove-service=cockpit

# 拒绝 ICMP 重定向
firewall-cmd --permanent --add-rich-rule='rule protocol value="icmp" reject'

# 重新加载配置
firewall-cmd --reload
```

### 4.2 Iptables 基础规则（CentOS 6/Ubuntu）

```bash
# 清除默认规则
iptables -F
iptables -X
iptables -Z

# 默认策略：丢弃所有入站流量，允许出站
iptables -P INPUT DROP
iptables -P FORWARD DROP
iptables -P OUTPUT ACCEPT

# 允许已建立的连接
iptables -A INPUT -m state --state ESTABLISHED,RELATED -j ACCEPT

# 允许回环接口
iptables -A INPUT -i lo -j ACCEPT

# 允许 SSH（修改端口 2222）
iptables -A INPUT -p tcp --dport 2222 -j ACCEPT

# 允许 HTTP/HTTPS
iptables -A INPUT -p tcp --dport 80 -j ACCEPT
iptables -A INPUT -p tcp --dport 443 -j ACCEPT

# 限制 ICMP
iptables -A INPUT -p icmp --icmp-type echo-request -m limit --limit 1/s -j ACCEPT
iptables -A INPUT -p icmp --icmp-type echo-request -j DROP

# 防止 SYN Flood 攻击
iptables -A INPUT -p tcp --syn -m limit --limit 100/s --limit-burst 200 -j ACCEPT

# 记录并丢弃其他流量
iptables -A INPUT -j LOG --log-prefix "IPTABLES-DROP: "
iptables -A INPUT -j DROP

# 保存规则
iptables-save > /etc/iptables/rules.v4
```

### 4.3 关闭不必要的服务

```bash
# 列出所有监听端口
ss -tlnp

# 禁用不必要的服务
systemctl disable --now telnet.socket
systemctl disable --now rsh.socket
systemctl disable --now rlogin.socket
systemctl disable --now tftp.socket
systemctl disable --now nfs-server.service
systemctl disable --now cups.service
systemctl disable --now avahi-daemon.service
systemctl disable --now postfix.service  # 如无需邮件功能
```

## 5. 审计与日志

### 5.1 Auditd 配置

```bash
# 安装 auditd
yum install -y audit  # CentOS/RHEL
apt install -y auditd  # Ubuntu/Debian

# 配置审计规则：/etc/audit/rules.d/audit.rules
```

**审计规则配置：**

```ini
# 监控关键系统文件
-w /etc/passwd -p wa -k identity
-w /etc/shadow -p wa -k identity
-w /etc/group -p wa -k identity
-w /etc/gshadow -p wa -k identity
-w /etc/sudoers -p wa -k sudoers
-w /etc/ssh/sshd_config -p wa -k sshd_config

# 监控系统管理操作
-a always,exit -F arch=b64 -S execve -k process_execution
-a always,exit -F arch=b32 -S execve -k process_execution

# 监控权限提升
-w /usr/bin/su -p x -k privilege
-w /usr/bin/sudo -p x -k privilege

# 监控时间修改
-a always,exit -F arch=b64 -S adjtimex -S settimeofday -k time_change

# 监控内核模块加载
-w /sbin/insmod -p x -k kernel_modules
-w /sbin/modprobe -p x -k kernel_modules
-w /sbin/rmmod -p x -k kernel_modules

# 监控网络配置更改
-a always,exit -F arch=b64 -S sethostname -S setdomainname -k network_config

# 设置审计缓冲区大小（推荐 8192 以上）
-b 8192

# 审计日志失败模式
-f 1
```

### 5.2 Rsyslog 日志转发

```bash
# /etc/rsyslog.conf 或 /etc/rsyslog.d/remote.conf

# 将所有日志转发到集中式日志服务器
*.* @192.168.1.100:514    # 使用 UDP
*.* @@192.168.1.100:514   # 使用 TCP（推荐）

# 启动 rsyslog
systemctl enable rsyslog --now
```

### 5.3 日志留存与轮转

```bash
# /etc/logrotate.d/syslog
/var/log/cron
/var/log/maillog
/var/log/messages
/var/log/secure
/var/log/spooler
/var/log/audit/audit.log
{
    rotate 365           # 保留 365 份备份
    daily               # 每日轮转
    compress            # 启用压缩
    delaycompress       # 延迟压缩
    missingok           # 文件缺失不报错
    notifempty          # 空文件不轮转
    maxage 180          # 最多保留 180 天
    maxsize 500M        # 单文件最大 500MB
    postrotate
        /usr/bin/systemctl reload rsyslog > /dev/null 2>&1 || true
    endscript
}
```

审计日志需至少保留 **180 天**以上，建议配置日志远程集中存储，防止本地日志被篡改。

## 6. 补丁管理

### 6.1 安全更新策略

```bash
# CentOS/RHEL：仅安装安全更新
yum update --security -y

# Ubuntu/Debian：安装安全更新
apt-get update
apt-get upgrade -y
apt-get dist-upgrade -y

# 配置自动安全更新（CentOS）
yum install -y yum-cron
# /etc/yum/yum-cron.conf
# download_updates = yes
# apply_updates = yes
# emit_via = email

# 配置自动安全更新（Ubuntu）
apt-get install -y unattended-upgrades
dpkg-reconfigure --priority=low unattended-upgrades
```

### 6.2 补丁管理策略

| 漏洞严重级别 | 修复时限 | 说明 |
|------------|---------|------|
| 严重（Critical） | 72 小时 | 远程代码执行、权限提升等高危漏洞 |
| 高危（High） | 7 天 | 拒绝服务、信息泄露等 |
| 中危（Medium） | 30 天 | 特定条件下的漏洞利用 |
| 低危（Low） | 90 天 | 影响有限的低风险问题 |

- **每月第一个周末**：执行常规安全补丁更新
- **补丁安装前**：必须在测试环境验证，制定回滚方案
- **紧急补丁**：经过安全团队审批后可跳过测试直接部署

## 7. 内核参数安全优化

通过 `/etc/sysctl.conf` 或 `/etc/sysctl.d/99-security.conf` 配置内核参数。

```ini
# ========== 网络栈加固 ==========

# 禁用 IP 转发（除非系统用作路由器）
net.ipv4.ip_forward = 0
net.ipv6.conf.all.forwarding = 0

# 禁止接收 ICMP 重定向
net.ipv4.conf.all.accept_redirects = 0
net.ipv4.conf.default.accept_redirects = 0
net.ipv6.conf.all.accept_redirects = 0
net.ipv6.conf.default.accept_redirects = 0

# 禁止发送 ICMP 重定向
net.ipv4.conf.all.send_redirects = 0
net.ipv4.conf.default.send_redirects = 0

# 忽略源路由包
net.ipv4.conf.all.accept_source_route = 0
net.ipv4.conf.default.accept_source_route = 0
net.ipv6.conf.all.accept_source_route = 0
net.ipv6.conf.default.accept_source_route = 0

# 开启 SYN Flood 防护
net.ipv4.tcp_syncookies = 1

# 开启反向路径过滤（防 IP 伪造）
net.ipv4.conf.all.rp_filter = 1
net.ipv4.conf.default.rp_filter = 1

# 禁止记录冗余连接超时日志
net.ipv4.tcp_syncookies = 1

# ========== 内核参数加固 ==========

# 限制内核日志访问
kernel.dmesg_restrict = 1

# 限制内核指针暴露
kernel.kptr_restrict = 2

# 开启地址空间布局随机化（ASLR）
kernel.randomize_va_space = 2

# 禁止通过 SysRq 键执行危险操作
kernel.sysrq = 0

# 核心转储限制
fs.suid_dumpable = 0

# 限制用户空间访问 MSR
kernel.kexec_load_disabled = 1
```

## 8. 基线检查脚本

### 8.1 使用 CIS Benchmark 工具

```bash
#!/bin/bash
# Linux 安全基线检查脚本

echo "========== Linux 安全基线检查 =========="
echo "检查时间：$(date)"
echo ""

# 1. 密码策略检查
echo "[1] 密码策略检查"
grep "^minlen" /etc/security/pwquality.conf 2>/dev/null || echo "   FAIL: minlen 未配置"
grep "^dcredit" /etc/security/pwquality.conf 2>/dev/null || echo "   FAIL: dcredit 未配置"

# 2. 登录锁定检查
echo "[2] 登录锁定检查"
grep "pam_faillock" /etc/pam.d/system-auth 2>/dev/null || echo "   FAIL: faillock 未配置"

# 3. SSH 安全配置检查
echo "[3] SSH 安全配置检查"
grep "^PermitRootLogin no" /etc/ssh/sshd_config && echo "   PASS: root 登录已禁用" || echo "   FAIL: root 登录未禁用"
grep "^Protocol 2" /etc/ssh/sshd_config && echo "   PASS: SSHv2 已启用" || echo "   FAIL: SSHv2 未启用"

# 4. 关键文件权限检查
echo "[4] 文件权限检查"
stat -c "%a %n" /etc/shadow | grep "^600" && echo "   PASS: shadow 权限正确" || echo "   FAIL: shadow 权限不正确"
stat -c "%a %n" /etc/passwd | grep "^644" && echo "   PASS: passwd 权限正确" || echo "   FAIL: passwd 权限不正确"

# 5. SUID 文件检查
echo "[5] SUID 文件检查"
find / -perm -4000 -type f 2>/dev/null | wc -l | awk '{print "   发现 "$1" 个 SUID 文件"}'

# 6. 防火墙状态检查
echo "[6] 防火墙状态检查"
systemctl is-active firewalld 2>/dev/null && echo "   PASS: firewalld 运行中" || echo "   WARN: firewalld 未运行"

# 7. 审计服务检查
echo "[7] 审计服务检查"
systemctl is-active auditd 2>/dev/null && echo "   PASS: auditd 运行中" || echo "   FAIL: auditd 未运行"

echo ""
echo "========== 检查完成 =========="
```

### 8.2 自动化合规工具

推荐使用以下工具进行自动化基线检查：

- **Lynis** — 开源安全审计工具，覆盖全面的系统安全扫描
  ```bash
  wget https://cisofy.com/files/lynis-3.0.9.tar.gz
  tar xzf lynis-3.0.9.tar.gz
  cd lynis && ./lynis audit system
  ```

- **OpenSCAP** — 符合 SCAP 标准的合规检查工具
  ```bash
  yum install -y openscap-scanner scap-security-guide
  oscap xccdf eval \
    --profile xccdf_org.ssgproject.content_profile_cis \
    --results scan-results.xml \
    --report scan-report.html \
    /usr/share/xml/scap/ssg/content/ssg-rhel7-ds.xml
  ```

---

**文档版本：** v2.0  
**适用系统：** CentOS 7/8、RHEL 7/8/9、Ubuntu 20.04/22.04 LTS  
**最后更新：** 2026-05-28  
**维护单位：** 安全运维团队
