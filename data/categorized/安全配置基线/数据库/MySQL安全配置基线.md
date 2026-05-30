# MySQL 安全配置基线

## 1. 安装与版本管理

### 1.1 版本选择

始终使用 MySQL 官方发布的最新稳定版本。版本选择应遵循以下原则：

```sql
-- 确认 MySQL 版本
SELECT VERSION();
-- 确认是否使用 Oracle MySQL 官方版本而非 MariaDB 或其他分支
SHOW VARIABLES LIKE 'version_comment';
```

**版本策略：**
- 生产环境优先使用 MySQL 8.0.x 或 8.4.x LTS 版本
- 避免使用 MySQL 5.7 及更早版本（已结束生命周期，不再提供安全补丁）
- 在版本发布后 6 个月内完成升级

### 1.2 最小化安装

```bash
# 仅安装必要的 MySQL 组件，避免安装客户端工具以外的组件
# RHEL/CentOS
yum install -y mysql-server

# Ubuntu/Debian
apt-get install -y mysql-server

# 删除不必要的默认数据库和用户
mysql -u root -p -e "DROP DATABASE IF EXISTS test;"
mysql -u root -p -e "DELETE FROM mysql.db WHERE Db='test' OR Db='test\\_%';"
mysql -u root -p -e "FLUSH PRIVILEGES;"
```

### 1.3 安装后安全初始化

MySQL 安装完成后，必须运行安全初始化脚本：

```bash
mysql_secure_installation
```

该脚本将引导完成以下操作：
1. 设置 root 密码
2. 删除匿名用户
3. 禁止 root 远程登录
4. 删除 test 数据库
5. 重新加载权限表

## 2. 账户安全

### 2.1 删除匿名账户与默认账户

```sql
-- 查看所有用户
SELECT User, Host, authentication_string FROM mysql.user;

-- 删除匿名用户（用户名为空）
DELETE FROM mysql.user WHERE User='';

-- 删除默认的空账户
DROP USER IF EXISTS ''@'localhost';
DROP USER IF EXISTS ''@'%';

-- 删除测试用户（如有）
DROP USER IF EXISTS 'test'@'localhost';
DROP USER IF EXISTS 'test'@'%';

-- 刷新权限
FLUSH PRIVILEGES;
```

### 2.2 Root 强密码策略

设置 root 密码长度至少 20 位，包含大小写字母、数字和特殊字符：

```sql
-- 修改 root 密码（使用加密函数）
ALTER USER 'root'@'localhost' IDENTIFIED BY 'MyStr0ng!P@ssw0rd#2026!Secure@DB';

-- 密码过期策略配置
-- 设置密码最长使用期限为 90 天
ALTER USER 'root'@'localhost' PASSWORD EXPIRE INTERVAL 90 DAY;

-- 设置密码最短使用期限为 7 天
ALTER USER 'root'@'localhost' PASSWORD REUSE INTERVAL 365 DAY;
```

### 2.3 全局密码策略（MySQL 8.0+）

```sql
-- 启用密码验证策略（需安装 validate_password 组件）
INSTALL COMPONENT 'file://component_validate_password';

-- 查看当前密码策略
SHOW VARIABLES LIKE 'validate_password%';

-- 配置密码策略参数
SET GLOBAL validate_password.length = 20;
SET GLOBAL validate_password.mixed_case_count = 1;
SET GLOBAL validate_password.number_count = 1;
SET GLOBAL validate_password.special_char_count = 1;
SET GLOBAL validate_password.policy = STRONG;  -- 0=低, 1=中, 2=强
```

### 2.4 账户锁定策略

```sql
-- 配置登录失败锁定（需安装 connection_control 插件）
INSTALL PLUGIN connection_control SONAME 'connection_control.so';

-- 设置连续失败 3 次后开始延迟
SET GLOBAL connection_control_failed_connections_threshold = 3;

-- 设置每次延迟时间为 1000 毫秒（1 秒）
SET GLOBAL connection_control_min_connection_delay = 1000;

-- 设置最大延迟时间为 3600000 毫秒（1 小时）
SET GLOBAL connection_control_max_connection_delay = 3600000;

-- 查看失败登录记录
SELECT * FROM information_schema.CONNECTION_CONTROL_FAILED_LOGIN_ATTEMPTS;
```

## 3. 访问控制

### 3.1 权限最小化原则

所有数据库账户应仅授予完成其功能所需的最小权限，严禁使用 root 账户进行日常操作。

```sql
-- 创建业务账户并授予最小权限
-- 只读账户：仅 SELECT 权限
CREATE USER 'readonly_user'@'192.168.%.%' IDENTIFIED BY 'Read0nly#P@ss!2026';
GRANT SELECT ON `app_db`.* TO 'readonly_user'@'192.168.%.%';

-- 应用账户：仅 DML 权限（SELECT, INSERT, UPDATE, DELETE）
CREATE USER 'app_user'@'192.168.%.%' IDENTIFIED BY 'AppUs3r!P@ss2026';
GRANT SELECT, INSERT, UPDATE, DELETE ON `app_db`.* TO 'app_user'@'192.168.%.%';

-- 运维账户：仅 DDL 权限
CREATE USER 'dba_user'@'127.0.0.1' IDENTIFIED BY 'DBAStr0ng!P@ss2026';
GRANT ALL PRIVILEGES ON `app_db`.* TO 'dba_user'@'127.0.0.1';
GRANT CREATE, ALTER, DROP, INDEX, CREATE VIEW ON `app_db`.* TO 'dba_user'@'127.0.0.1';

-- 定时任务账户：仅 EVENT 和 TRIGGER 权限
CREATE USER 'job_user'@'127.0.0.1' IDENTIFIED BY 'JobUs3r!P@ss2026';
GRANT EVENT, TRIGGER ON `app_db`.* TO 'job_user'@'127.0.0.1';

-- 禁止授予 SUPER、FILE、PROCESS、SHUTDOWN 等管理员权限给非管理员
-- 检查是否存在不安全的权限授予
SELECT * FROM mysql.user WHERE Super_priv='Y' OR File_priv='Y' OR Process_priv='Y';
```

### 3.2 三权分离原则

按照安全管理要求，将数据库管理权限分离为三类角色：

| 角色 | 职责范围 | 权限控制 |
|------|---------|---------|
| 系统管理员 | 数据库安装、配置、备份、性能调优 | 拥有数据库级管理权限，但无权查看业务数据 |
| 安全审计员 | 审计日志审查、安全策略制定 | 仅有审计日志读取权限，无业务数据访问权 |
| 业务操作员 | 业务数据的增删改查 | 仅有业务数据操作权限，无系统配置权限 |

```sql
-- 安全审计员账户（仅审计日志访问）
CREATE USER 'auditor'@'127.0.0.1' IDENTIFIED BY 'Aud1t0r!P@ss2026';
GRANT SELECT ON mysql.audit_log.* TO 'auditor'@'127.0.0.1';
GRANT SELECT ON mysql.general_log TO 'auditor'@'127.0.0.1';
GRANT SELECT ON mysql.slow_log TO 'auditor'@'127.0.0.1';
```

## 4. 网络配置

### 4.1 绑定地址限制

```ini
# /etc/my.cnf 或 /etc/mysql/mysql.conf.d/mysqld.cnf

[mysqld]
# 仅监听本地回环地址
bind-address = 127.0.0.1

# 如需指定具体网卡，使用内网 IP 地址
# bind-address = 192.168.1.10

# 禁止监听所有网络接口
# bind-address = 0.0.0.0  ← 严禁使用此配置
```

### 4.2 修改默认端口

```ini
[mysqld]
# 修改 MySQL 默认端口 3306 为非标准端口
port = 3307

# 确保配置文件权限正确
# chmod 600 /etc/my.cnf
# chmod 600 /etc/mysql/mysql.conf.d/mysqld.cnf
```

### 4.3 禁止非授权远程访问

```sql
-- 移除所有通配符主机（'%'）授权
REVOKE ALL PRIVILEGES, GRANT OPTION FROM 'root'@'%';
DROP USER IF EXISTS 'root'@'%';

-- 查看所有远程访问用户
SELECT User, Host FROM mysql.user WHERE Host NOT IN ('localhost', '127.0.0.1', '::1');

-- 仅允许特定 IP 段的远程访问
CREATE USER 'app_user'@'192.168.10.%' IDENTIFIED BY 'AppUs3r!P@ss2026';
CREATE USER 'dba_user'@'10.0.0.0/255.255.255.0' IDENTIFIED BY 'DBAStr0ng!P@ss2026';

-- 拒绝所有其他远程连接
-- 使用防火墙规则实现
```

### 4.4 防火墙配置

```bash
# firewalld 配置（推荐）
firewall-cmd --permanent --add-rich-rule='rule family="ipv4" source address="192.168.10.0/24" port protocol="tcp" port="3307" accept'
firewall-cmd --permanent --remove-port=3306/tcp  # 关闭默认端口
firewall-cmd --reload

# iptables 配置
iptables -A INPUT -p tcp --dport 3307 -s 192.168.10.0/24 -j ACCEPT
iptables -A INPUT -p tcp --dport 3307 -j DROP
```

## 5. 传输加密

### 5.1 启用 SSL/TLS 加密连接

```sql
-- 检查是否支持 SSL
SHOW VARIABLES LIKE 'have_ssl';
SHOW VARIABLES LIKE 'have_openssl';
```

```ini
# /etc/my.cnf —— SSL/TLS 配置

[mysqld]
# 启用 SSL
ssl = ON

# SSL 证书路径
ssl-ca = /etc/mysql/ssl/ca.pem
ssl-cert = /etc/mysql/ssl/server-cert.pem
ssl-key = /etc/mysql/ssl/server-key.pem

# 要求使用 SSL（MySQL 8.0+）
require_secure_transport = ON

# SSL 密码套件
ssl-cipher = TLS_AES_256_GCM_SHA384:TLS_CHACHA20_POLY1305_SHA256

# 禁止旧版 TLS
tls_version = TLSv1.2,TLSv1.3
```

### 5.2 配置客户端 SSL 连接

```sql
-- 创建用户时要求 SSL
CREATE USER 'app_user'@'192.168.10.%' IDENTIFIED BY 'AppUs3r!P@ss2026' REQUIRE SSL;

-- 要求 X509 证书认证
CREATE USER 'secure_user'@'192.168.10.%' IDENTIFIED BY 'SecureUs3r!P@ss2026' REQUIRE X509;

-- 现有的用户添加 SSL 要求
ALTER USER 'app_user'@'192.168.10.%' REQUIRE SSL;

-- 客户端连接示例
mysql --ssl-mode=REQUIRED -h 192.168.1.10 -P 3307 -u app_user -p
```

## 6. 审计日志

### 6.1 启用审计日志

MySQL 企业版提供审计日志插件，社区版可开启通用查询日志和慢查询日志：

```ini
# /etc/my.cnf

[mysqld]
# 通用查询日志（记录所有 SQL 操作）
general_log = ON
general_log_file = /var/log/mysql/mysql_query.log

# 慢查询日志
slow_query_log = ON
slow_query_log_file = /var/log/mysql/mysql_slow.log
long_query_time = 2
log_queries_not_using_indexes = ON

# 记录未使用密码的登录尝试
log_warnings = 2

# 记录连接信息
log_error_verbosity = 3

# 错误日志
log_error = /var/log/mysql/mysql_error.log
```

### 6.2 审计日志管理

```sql
-- 安装审计日志插件（MySQL 企业版）
INSTALL PLUGIN audit_log SONAME 'audit_log.so';

-- 配置审计日志格式为 JSON
SET GLOBAL audit_log_format = 'JSON';

-- 配置审计日志策略
SET GLOBAL audit_log_policy = 'ALL';  -- 记录所有操作

-- 查看审计日志配置
SHOW VARIABLES LIKE 'audit_log%';
```

### 6.3 日志保留策略

```bash
# /etc/logrotate.d/mysql
/var/log/mysql/*.log
/var/log/mysql/audit.log
{
    daily
    rotate 180
    compress
    delaycompress
    missingok
    notifempty
    create 640 mysql mysql
    maxsize 1G
    postrotate
        # 刷新 MySQL 日志
        if [ -f /var/run/mysqld/mysqld.pid ]; then
            kill -USR1 `cat /var/run/mysqld/mysqld.pid`
        fi
    endscript
}
```

## 7. 备份恢复

### 7.1 备份策略

```bash
#!/bin/bash
# MySQL 全量备份脚本（每日执行）

BACKUP_DIR="/data/backup/mysql/full"
DATE=$(date +%Y%m%d_%H%M%S)
DB_USER="backup_user"
DB_PASS="B@ckup!Pass2026"
DB_NAME="app_db"
RETENTION_DAYS=30

# 创建备份目录
mkdir -p ${BACKUP_DIR}/${DATE}

# 执行全量备份
mysqldump \
  --single-transaction \
  --routines \
  --triggers \
  --events \
  --master-data=2 \
  --flush-logs \
  --set-gtid-purged=ON \
  --user=${DB_USER} \
  --password=${DB_PASS} \
  --databases ${DB_NAME} \
  | gzip > ${BACKUP_DIR}/${DATE}/app_db_full.sql.gz

# 备份加密（使用 GPG）
gpg --encrypt --recipient backup-team@company.com \
  ${BACKUP_DIR}/${DATE}/app_db_full.sql.gz

# 删除原始未加密文件
rm -f ${BACKUP_DIR}/${DATE}/app_db_full.sql.gz

# 删除超过保留期限的备份
find ${BACKUP_DIR} -type d -mtime +${RETENTION_DAYS} -exec rm -rf {} \;

# 验证备份完整性
mysqlcheck --all-databases --check --user=${DB_USER} --password=${DB_PASS}
```

### 7.2 增量备份脚本（每小时）

```bash
#!/bin/bash
# MySQL 增量备份脚本（每小时执行）

BACKUP_DIR="/data/backup/mysql/incremental"
DATE=$(date +%Y%m%d_%H%M%S)
BASE_DIR="/data/backup/mysql/full"

# 基于最新的全量备份执行增量备份
mysqlbackup \
  --backup-dir=${BACKUP_DIR}/${DATE} \
  --backup-base-dir=$(ls -td ${BASE_DIR}/*/ | head -1) \
  --incremental \
  --user=backup_user \
  --password=B@ckup!Pass2026 \
  backup
```

### 7.3 恢复演练

```sql
-- 每季度执行一次恢复演练，记录恢复时间和数据完整性

-- 步骤 1：创建测试数据库用于恢复验证
CREATE DATABASE recovery_test;

-- 步骤 2：导入全量备份
-- mysql -u root -p recovery_test < /data/backup/mysql/full/20260528_020000/app_db_full.sql

-- 步骤 3：应用增量备份
-- mysql -u root -p recovery_test < /data/backup/mysql/incremental/20260528_030000/incremental.sql

-- 步骤 4：验证数据完整性
SELECT COUNT(*) FROM recovery_test.important_table;
CHECK TABLE recovery_test.important_table;

-- 步骤 5：记录恢复时间
SELECT NOW() AS recovery_completed_at;
```

## 8. 安全配置检查

### 8.1 安全扫描脚本

```sql
-- MySQL 安全配置检查 SQL 脚本

-- 1. 检查版本
SELECT VERSION() AS mysql_version;
SHOW VARIABLES LIKE 'version_comment';

-- 2. 检查匿名用户
SELECT 'Anonymous Users' AS check_name, COUNT(*) AS count
FROM mysql.user WHERE User = '';

-- 3. 检查空密码用户
SELECT 'Empty Password Users' AS check_name, COUNT(*) AS count
FROM mysql.user WHERE authentication_string = '' OR authentication_string IS NULL;

-- 4. 检查 root 远程访问
SELECT 'Root Remote Access' AS check_name, COUNT(*) AS count
FROM mysql.user WHERE User = 'root' AND Host <> 'localhost';

-- 5. 检查通配符主机
SELECT 'Wildcard Host' AS check_name, COUNT(*) AS count
FROM mysql.user WHERE Host = '%';

-- 6. 检查 SSL 启用情况
SHOW VARIABLES LIKE 'have_ssl';
SHOW VARIABLES LIKE 'ssl_ca';

-- 7. 检查弱密码策略
SHOW VARIABLES LIKE 'validate_password%';

-- 8. 检查审计日志
SHOW VARIABLES LIKE 'general_log';
SHOW VARIABLES LIKE 'slow_query_log';

-- 9. 检查端口设置
SHOW VARIABLES LIKE 'port';

-- 10. 检查绑定地址
SHOW VARIABLES LIKE 'bind_address';

-- 11. 检查文件权限（操作系统层面）
\! stat -c "%a %n" /etc/my.cnf
\! stat -c "%a %n" /etc/mysql/mysql.conf.d/mysqld.cnf
```

### 8.2 推荐安全扫描工具

| 工具名称 | 说明 | 推荐度 |
|---------|------|-------|
| **MySQLTuner-perl** | 自动化的 MySQL 性能和安全配置检查 | 高 |
| **sqlmap** | SQL 注入检测工具，用于检查应用层安全 | 中 |
| **Scuba** | Docker 环境下 MySQL 安全检查 | 中 |
| **OpenSCAP** | 包含 MySQL 数据库安全基线扫描 | 高 |

```bash
# 使用 MySQLTuner 检查配置
wget https://raw.githubusercontent.com/major/MySQLTuner-perl/master/mysqltuner.pl
perl mysqltuner.pl --user root --pass 'MyStr0ng!P@ssw0rd#2026!Secure@DB'
```

---

**文档版本：** v2.0  
**适用数据库：** MySQL 8.0+ / 8.4 LTS  
**最后更新：** 2026-05-28  
**维护单位：** 数据库安全团队
