# 阿里云 ECS 部署手册

## 1. 服务器与域名

建议使用安装了 Docker Engine 和 Docker Compose 的 Ubuntu 22.04/24.04 ECS。安全组只开放：

- `22/tcp`：仅允许运维 IP。
- `80/tcp`：证书签发和 HTTP 跳转。
- `443/tcp`：正式网页。

PostgreSQL 的 `5432` 端口不要加入安全组，也不要在 Compose 中映射到宿主机。将已备案域名解析到 ECS 公网 IP。

## 2. 准备配置

复制配置模板：

```bash
cp .env.example .env
```

至少替换以下项目：

- `APP_SECRET`：长随机字符串。
- `DATA_ENCRYPTION_KEY`：32 字节 URL-safe Base64 密钥。
- `INVITE_CODES`：`匿名编号:邀请码` 列表。
- `CBT_COURSE_VERSION`：网页结构化 CBT 课程版本；每次修改课程流程或评分逻辑时递增。
- `CBT_AGENT_VERSION`：旧 LLM CBT 兼容版本；每次修改其 Prompt 或实现逻辑时递增。
- `DAILY_CHAT_AGENT_VERSION`：Daily Chat 实验版本；修改对应 Prompt 或逻辑时递增。
- `ADMIN_PASSWORD`：管理员强密码。
- `POSTGRES_PASSWORD` 和 `DATABASE_URL` 中的密码，两处保持一致。
- `DATABASE_POOL_MODE=application`：ECS/Docker 使用应用侧连接池。
- Azure OpenAI 的 endpoint、key 和 deployment。
- `DOMAIN`：已解析到本机的域名。

生成密钥示例：

```bash
python3 -c 'import base64,secrets; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())'
```

`.env` 不得提交到 Git 或发送给测试者。

## 3. HTTPS 证书

Compose 中的 Nginx 从宿主机 `/etc/letsencrypt` 读取证书。首次启动前，使用 Certbot 为 `DOMAIN` 申请证书，确保证书位于：

```text
/etc/letsencrypt/live/<DOMAIN>/fullchain.pem
/etc/letsencrypt/live/<DOMAIN>/privkey.pem
```

也可以把阿里云 SSL 证书放到相同目录结构中。证书就绪后启动服务：

```bash
docker compose up -d --build
```

应用容器启动时会先执行 `alembic upgrade head`，再启动两个 Web worker。检查状态：

```bash
docker compose ps
curl -I https://<DOMAIN>/healthz
```

## 4. 数据备份

`scripts/backup_to_oss.sh` 会执行 PostgreSQL 导出、AES-256 加密并上传到 OSS。宿主机需要安装 `pg_dump`、`openssl` 和 `ossutil`，并配置：

```text
DATABASE_URL
OSS_BUCKET
BACKUP_ENCRYPTION_PASSWORD
```

使用系统定时任务每天执行一次，并在 OSS 生命周期规则中设置符合实验周期的保留时间。恢复时先从 OSS 下载，使用相同密码解密、解压，再通过 `psql` 导入。

## 5. 更新与回滚

更新前先完成一次备份，然后拉取代码并执行：

```bash
docker compose build app
docker compose run --rm app alembic upgrade head
docker compose up -d
```

如需回滚应用版本，先切回上一版本代码再重新构建。不要在未核对迁移兼容性的情况下直接执行数据库 downgrade。

## 6. 运维检查

- 确认浏览器只能通过 HTTPS 访问。
- 确认页面源代码、网络响应和容器日志中没有 Azure 密钥。
- 确认 ECS 安全组未开放 PostgreSQL。
- 定期测试 OSS 备份可以解密和恢复。
- 邀请码泄露时修改 `.env` 中对应邀请码并重启应用；启动过程会更新其 Argon2 哈希。
