# 官方底座核查

2026-12-09 获取 https://github.com/fastapi/full-stack-fastapi-template 标签 0.12.0，提交 84c5a9e11a9e58262599e3d772f5386924e02ca7（上游提交日期 2026-08-12）。这是工程选定的已发布基线，不是对全部功能已验证的声明。

已读源码：backend/app/core/config.py、security.py、api/main.py、models.py、tests/conftest.py、app/alembic、frontend/package.json、vite.config.ts、openapi-ts.config.ts、compose.yml、LICENSE。

后端位于 backend/app，迁移位于 backend/app/alembic（五个原始 revision），测试 backend/tests。uv workspace 锁定 uv.lock，Python >=3.14。前端 React 19、Vite、TypeScript、Tailwind 4、shadcn/ui（Radix）、TanStack Router/Query，锁定 bun.lock。构建输出 backend/app/frontend，由 FastAPI 同域提供。开发 Vite 分端口时需设置 VITE_API_URL，默认空值适合同域构建。OpenAPI 客户端由 @hey-api/openapi-ts 生成，不手改生成文件。

已有：用户管理、注册、JWT、Argon2（兼容 bcrypt 升级）、邮件恢复、用户所属 Item 示例、API 文档、迁移、Pytest、Playwright、Compose/Traefik。没有企业 RBAC、部门、字段权限、客户、订单、库存、审计、业务事件、私有对象存储或 AI；这些均须逐步扩展。开发模式包含 /private/users 测试助手，公开部署必须关闭。

## 主要依赖登记

准确解析版本以 uv.lock/bun.lock 为准。保留 MIT LICENSE；本表是主要组件许可登记，传递依赖完整 SBOM 和发布前授权复核仍待完成。

|组件/官方来源|固定或验证版本|许可证|目的/风险|
|---|---|---|---|
|[官方模板](https://github.com/fastapi/full-stack-fastapi-template)|0.12.0 / 上述 SHA|MIT|工程底座，保留版权|
|[Python](https://python.org)|3.14.7|PSF|运行时|
|[FastAPI](https://github.com/fastapi/fastapi)|0.141.1|MIT|REST/认证集成|
|[SQLModel](https://github.com/fastapi/sqlmodel)|0.0.39|MIT|ORM模型|
|[SQLAlchemy](https://github.com/sqlalchemy/sqlalchemy)|2.0.51|MIT|事务与SQL|
|[Alembic](https://github.com/sqlalchemy/alembic)|1.18.5|MIT|迁移|
|[PostgreSQL](https://postgresql.org)|18.6 本机；Compose为18标签|PostgreSQL License|核心数据库；镜像 digest 待验证固定|
|[psycopg](https://github.com/psycopg/psycopg)|3.3.4|LGPL-3.0（驱动），二进制分发另核查附带库|数据库连接，发布保留许可义务|
|[React](https://github.com/facebook/react)|19.2.8（锁文件）|MIT|前端|
|[Vite](https://github.com/vitejs/vite)|8.2.0（锁文件）|MIT|构建|
|[TypeScript](https://github.com/microsoft/TypeScript)|6.0.3（锁文件）|Apache-2.0|类型检查|
|[shadcn/ui](https://github.com/shadcn-ui/ui)|源码组件随模板 SHA|MIT|复用组件|
|[Tailwind](https://github.com/tailwindlabs/tailwindcss)|4.3.3（锁文件）|MIT|样式|
|[Pytest](https://github.com/pytest-dev/pytest)|9.1.1|MIT|后端测试|
|[Playwright](https://github.com/microsoft/playwright)|1.62.1（锁文件）|Apache-2.0|端到端测试；浏览器许可另行保留|
|[Bun](https://github.com/oven-sh/bun)|1.3.11 本机|MIT|上游前端包管理|

Docker Engine/Compose 尚不可用；Docker Desktop 在商业环境的授权适用条件须在选择安装方式时核查，本项目未安装或购买。不需要启用 FastAPI Cloud 或任何收费服务。对象存储组件尚未选择/接入。
