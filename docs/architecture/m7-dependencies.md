# M7 第三方依赖、许可和漏洞核对

2026-12-11。基线16f96f6；修复前快照79个Python分发、360个根node_modules包；修复后含workspace/nested的实际79/441清单见末节。`uv run python scripts/audit_dependencies.py`可重跑，完整原始清单.local/m7-dependencies.json。不是递归完整SBOM，也不是法律意见；nested与平台特定二进制须在最终Linux镜像复核。

## 来源、用途与商业边界

固定Full Stack FastAPI Template 0.12.0（MIT），未发现新增付费商业组件。直接运行依赖见backend/pyproject.toml、frontend/package.json；packages/react-email只用于邮件模板开发/静态导出，不作为业务Next服务器。清单的usage列取实际声明；transitive/build-tool不能据此一概认定仅开发。

MIT/BSD/ISC/Apache等须保留各自版权和许可；不能把“免费”解释为无义务。psycopg及psycopg-binary元数据LGPL-3.0-only，certifi/pathspec/LightningCSS为MPL，sharp平台二进制包含LGPL组件，caniuse-lite为CC-BY-4.0；客户交付镜像/二进制前要保留通知、来源及适用源代码/替换权等许可材料。未修改这些库；不据此要求公开全部业务代码，也不作不需任何合规工作的承诺。

参考：[Psycopg实际版本许可](https://github.com/psycopg/psycopg/blob/3.3.4/LICENSE.txt)、[MPL官方FAQ](https://www.mozilla.org/en-US/MPL/2.0/FAQ/)、[sharp许可](https://sharp.pixelplumbing.com/install/#licensing)。自有app/emails/frontend未独立声明许可证，按项目LICENSE和客户交付合同确认，不视为第三方付费组件。

## 实际漏洞检查（修复前快照）

- Bandit1.9.4，Python3.14.7：`uvx --from bandit bandit -r backend/app -x backend/app/frontend,backend/app/alembic -f json -o .local/m7-bandit.json`：14826LOC、37 LOW（全部B101 assert）、0 MEDIUM/HIGH；退出1是检测到问题，不是扫描崩溃。没有为消除低风险提示全面改写正常业务。
- pip-audit2.10.1：`uv export --frozen --no-hashes --no-emit-project --format requirements-txt -o .local/m7-requirements-audit.txt` 后 `uvx pip-audit -r .local/m7-requirements-audit.txt --no-deps --disable-pip --format json --output .local/m7-pip-audit.json`：25公告记录/5包，包含dev、重复别名；没有执行本地editable项目安装。
- Bun1.3.11：`bun audit --json > .local/m7-bun-audit.json`：97公告/22包，包含邮件开发链Next/Engine.IO，不能称97个生产可利用漏洞。

|包（基线）|扫描记录|最小修复方向/可达性|
|---|---:|---|
|anyio4.14.1|3|4.14.2；HTTP异步运行链|
|certifi2026.6.17|2（同ID重复）|2026.10.18；TLS信任数据|
|dnspython2.8.0|2|2.9.2；邮箱DNS校验链|
|PyJWT2.13.0|15|2.15.0；实际固定HS256 SECRET_KEY，不用JWK/远程密钥或跨模式共享options，因此相关前提不成立，不夸大为可伪造当前JWT|
|urllib3 2.7.0|3|2.8.0；Sentry等HTTP链|
|Axios1.18.0|12|1.20.0；浏览器SDK，Node适配器多数不达，prototype gadget仍需先有污染前提|
|Zod4.4.3|1|4.6.6；超大集合校验内存耗尽，业务浏览器schema使用需控制输入|
|Vite8.2.0|6|8.2.4以上；开发服务，不在生产静态服务运行|

PyJWT无fix记录PYSEC-2026-4146要求复用可变options跨关闭/开启签名，本项目未传options，属当前不可达已记录项；[空JWK公告](https://github.com/advisories/GHSA-pxh4-856f-4h89)只影响空oct JWK分支。[Axios fetch公告](https://github.com/advisories/GHSA-vh66-26gq-q6x8)明确需原型污染前提。锁文件安全更新及修复后复扫由根执行并另追加，不为了全部清零任意升级全部依赖。

其余构建/开发链：Babel、Browserslist、brace-expansion、cross-spawn、Engine.IO、fast-uri、follow-redirects、glob、js-yaml、minimatch、nanoid、Next、picomatch、PostCSS、Seroval、sharp、source-map-js、ws等公告与URL在原JSON；第三方输入处理或公开dev server会改变可达性，部署不得公开开发服务器。Next/Seroval等critical标签不证明当前FastAPI业务有远程代码执行。

## 安全更新后实际复扫（当前结果）

根定向安全升级并安装后，本审查Agent重新实际运行相同工具：

- Python79个依赖：pip-audit2.10.1退出0、0已知漏洞（.local/m7-pip-audit-final.json）。实际anyio4.14.2、certifi2026.11.20、dnspython2.9.2、PyJWT2.15.1、urllib3 2.8.0；不是仅修改声明未安装。
- 前端Axios1.20.0、Zod4.6.6、Vite8.2.4已安装；Bun审计仍退出非零：79公告/20包（.local/m7-bun-audit-final.json），没有报告全部清零。
- Bandit1.9.4较早排除迁移/静态为15420LOC、36 LOW；根最终重新扫描整个backend/app（含迁移），命令 `uvx --from bandit==1.9.4 bandit -r backend/app -f json -o .local/m7-bandit-final.json`，17325LOC、38 LOW（全部B101 assert）、0 MEDIUM/HIGH，当前同名JSON是此扩大范围结果。退出1表示发现低风险提示，不能算命令未执行。

剩余项按路径分级：

|残余类别|实际依赖/路径|当前可达性及处理|
|---|---|---|
|邮件开发/预览服务|Next16.2.6、Engine.IO、ws、sharp和Next自带PostCSS8.4.31|packages/react-email开发/导出；生产FastAPI+静态React不启动Next/邮件预览，不把其critical标签认定本应用RCE；禁止公开开发服务，升级模板工具前单独回归（P2）|
|生成与构建依赖|@tanstack/router-generator和router-plugin嵌套Zod4.4.3、@hey-api/shared的cross-spawn7.0.6、Babel、Browserslist、glob等|直接业务Zod已4.6.6；旧Zod不处理运行中业务输入；当前只编译受控项目文件/OpenAPI，未经审查不得生成不可信模板/命令（P2）|
|Node网络适配|follow-redirects1.16.0、fast-uri等|Axios当前业务SDK使用浏览器XHR；Node HTTP/redirect路径非服务端代理，不对用户URL执行服务端抓取；未来接入SSR/代理须重新评估（P2）|
|Seroval1.5.4|TanStack router-core的依赖|公告针对fromJSON/fromCrossJSON/SSR hydration反序列化。当前纯SPA没有服务器序列化payload或业务fromJSON入口；无已知可达调用链，不冒称组件无漏洞（P2）|
|CSS/源码工具|PostCSS/source-map-js、nanoid、js-yaml/minimatch/picomatch等|受控源码构建路径；生产不接收客户CSS/源码给构建器。根PostCSS随Vite已8.5.26，但Next嵌套旧版仍在锁（P2）|

这不是无风险豁免：若上线架构、模板来源、SSR或构建输入变化，须重评上述前提。不存在必须付费才能修复的组件，本轮没有采购或引入商业服务。未安装的Linux/其他平台二进制随目标镜像另验。

## 当前已安装版本/许可清单

`audit_dependencies.py`现递归根/workspace/nested node_modules（按目录去重防循环），本次实际79个Python分发、441个JavaScript包位置。完整位置/来源在.local/m7-dependencies.json，包含多个版本同名条目，不能只看根Zod就漏掉nested旧版。不是完整供应链/法律审计。


### Python

|组件|当前版本|许可元数据|用途|
|---|---|---|---|
|alembic|1.18.5|MIT|后端/工具，见锁与项目声明|
|annotated-doc|0.0.4|MIT|后端/工具，见锁与项目声明|
|annotated-types|0.7.0|License :: OSI Approved :: MIT License|后端/工具，见锁与项目声明|
|anyio|4.14.2|MIT|后端/工具，见锁与项目声明|
|app|0.1.0|UNKNOWN|后端/工具，见锁与项目声明|
|argon2-cffi|25.1.0|MIT|后端/工具，见锁与项目声明|
|argon2-cffi-bindings|25.1.0|MIT|后端/工具，见锁与项目声明|
|ast_serialize|0.5.0|MIT|后端/工具，见锁与项目声明|
|bcrypt|5.0.0|Apache-2.0|后端/工具，见锁与项目声明|
|certifi|2026.11.20|MPL-2.0|后端/工具，见锁与项目声明|
|cffi|2.0.0|MIT|后端/工具，见锁与项目声明|
|click|8.4.2|BSD-3-Clause|后端/工具，见锁与项目声明|
|colorama|0.4.6|License :: OSI Approved :: BSD License|后端/工具，见锁与项目声明|
|coverage|7.14.3|Apache-2.0|后端/工具，见锁与项目声明|
|detect-installer|0.1.0|0BSD|后端/工具，见锁与项目声明|
|dkimpy|1.1.8|BSD-like|后端/工具，见锁与项目声明|
|dnspython|2.9.2|ISC|后端/工具，见锁与项目声明|
|email-validator|2.3.0|Unlicense|后端/工具，见锁与项目声明|
|emails|1.1.2|Apache License 2.0|后端/工具，见锁与项目声明|
|fastapi|0.141.1|MIT|后端/工具，见锁与项目声明|
|fastapi-cli|0.0.32|MIT|后端/工具，见锁与项目声明|
|fastapi-cloud-cli|0.21.0|MIT|后端/工具，见锁与项目声明|
|fastar|0.11.0|MIT|后端/工具，见锁与项目声明|
|greenlet|3.5.2|MIT AND PSF-2.0|后端/工具，见锁与项目声明|
|h11|0.16.0|MIT|后端/工具，见锁与项目声明|
|httpcore|1.0.9|BSD-3-Clause|后端/工具，见锁与项目声明|
|httptools|0.8.0|MIT|后端/工具，见锁与项目声明|
|httpx|0.28.1|BSD-3-Clause|后端/工具，见锁与项目声明|
|idna|3.18|BSD-3-Clause|后端/工具，见锁与项目声明|
|iniconfig|2.3.0|MIT|后端/工具，见锁与项目声明|
|Jinja2|3.1.6|License :: OSI Approved :: BSD License|后端/工具，见锁与项目声明|
|librt|0.11.0|MIT|后端/工具，见锁与项目声明|
|Mako|1.3.12|MIT|后端/工具，见锁与项目声明|
|markdown-it-py|4.2.0|License :: OSI Approved :: MIT License|后端/工具，见锁与项目声明|
|MarkupSafe|3.0.3|BSD-3-Clause|后端/工具，见锁与项目声明|
|mdurl|0.1.2|License :: OSI Approved :: MIT License|后端/工具，见锁与项目声明|
|mypy|2.1.0|MIT|后端/工具，见锁与项目声明|
|mypy_extensions|1.1.0|MIT|后端/工具，见锁与项目声明|
|packaging|26.2|Apache-2.0 OR BSD-2-Clause|后端/工具，见锁与项目声明|
|pathspec|1.1.1|License :: OSI Approved :: Mozilla Public License 2.0 (MPL 2.0)|后端/工具，见锁与项目声明|
|pluggy|1.6.0|MIT|后端/工具，见锁与项目声明|
|prek|0.4.11|MIT|后端/工具，见锁与项目声明|
|psycopg|3.3.4|LGPL-3.0-only|后端/工具，见锁与项目声明|
|psycopg-binary|3.3.4|LGPL-3.0-only|后端/工具，见锁与项目声明|
|puremagic|2.2.0|MIT|后端/工具，见锁与项目声明|
|pwdlib|0.3.0|License :: OSI Approved :: MIT License|后端/工具，见锁与项目声明|
|pycparser|3.0|BSD-3-Clause|后端/工具，见锁与项目声明|
|pydantic|2.13.4|MIT|后端/工具，见锁与项目声明|
|pydantic-extra-types|2.11.1|MIT|后端/工具，见锁与项目声明|
|pydantic-settings|2.14.2|MIT|后端/工具，见锁与项目声明|
|pydantic_core|2.46.4|MIT|后端/工具，见锁与项目声明|
|Pygments|2.20.0|BSD-2-Clause|后端/工具，见锁与项目声明|
|PyJWT|2.15.1|MIT|后端/工具，见锁与项目声明|
|pytest|9.1.1|MIT|后端/工具，见锁与项目声明|
|python-dateutil|2.9.0.post0|Dual License|后端/工具，见锁与项目声明|
|python-dotenv|1.2.2|BSD-3-Clause|后端/工具，见锁与项目声明|
|python-multipart|0.0.32|Apache-2.0|后端/工具，见锁与项目声明|
|PyYAML|6.0.3|MIT|后端/工具，见锁与项目声明|
|rich|15.0.0|MIT|后端/工具，见锁与项目声明|
|rich-toolkit|0.20.1|MIT|后端/工具，见锁与项目声明|
|rignore|0.7.6|MIT|后端/工具，见锁与项目声明|
|ruff|0.15.20|MIT|后端/工具，见锁与项目声明|
|sentry-sdk|2.66.1|MIT|后端/工具，见锁与项目声明|
|shellingham|1.5.4|ISC License|后端/工具，见锁与项目声明|
|six|1.17.0|MIT|后端/工具，见锁与项目声明|
|SQLAlchemy|2.0.51|MIT|后端/工具，见锁与项目声明|
|sqlmodel|0.0.39|MIT|后端/工具，见锁与项目声明|
|starlette|1.3.1|BSD-3-Clause|后端/工具，见锁与项目声明|
|tenacity|9.1.4|Apache 2.0|后端/工具，见锁与项目声明|
|ty|0.0.54|License :: OSI Approved :: MIT License|后端/工具，见锁与项目声明|
|typer|0.26.8|MIT|后端/工具，见锁与项目声明|
|typing-inspection|0.4.2|MIT|后端/工具，见锁与项目声明|
|typing_extensions|4.15.0|PSF-2.0|后端/工具，见锁与项目声明|
|tzdata|2026.2|Apache-2.0|后端/工具，见锁与项目声明|
|urllib3|2.8.0|MIT|后端/工具，见锁与项目声明|
|uvicorn|0.49.0|BSD-3-Clause|后端/工具，见锁与项目声明|
|watchfiles|1.2.0|MIT|后端/工具，见锁与项目声明|
|websockets|16.0|BSD-3-Clause|后端/工具，见锁与项目声明|
|zizmor|1.28.0|MIT|后端/工具，见锁与项目声明|

### JavaScript

|组件|当前版本|许可元数据|用途|
|---|---|---|---|
|@babel/code-frame|7.29.7|MIT|transitive/build-tool|
|@babel/code-frame|7.28.6|MIT|nested-transitive/build-tool|
|@babel/code-frame|7.28.6|MIT|nested-transitive/build-tool|
|@babel/code-frame|7.28.6|MIT|nested-transitive/build-tool|
|@babel/code-frame|7.28.6|MIT|nested-transitive/build-tool|
|@babel/code-frame|7.28.6|MIT|nested-transitive/build-tool|
|@babel/compat-data|7.28.6|MIT|transitive/build-tool|
|@babel/core|7.28.6|MIT|transitive/build-tool|
|@babel/generator|7.29.8|MIT|transitive/build-tool|
|@babel/generator|7.28.6|MIT|nested-transitive/build-tool|
|@babel/generator|7.28.6|MIT|nested-transitive/build-tool|
|@babel/generator|7.28.6|MIT|nested-transitive/build-tool|
|@babel/generator|7.28.6|MIT|nested-transitive/build-tool|
|@babel/generator|7.28.6|MIT|nested-transitive/build-tool|
|@babel/helper-compilation-targets|7.28.6|MIT|transitive/build-tool|
|@babel/helper-globals|7.28.0|MIT|transitive/build-tool|
|@babel/helper-module-imports|7.28.6|MIT|transitive/build-tool|
|@babel/helper-module-transforms|7.28.6|MIT|transitive/build-tool|
|@babel/helper-string-parser|7.29.7|MIT|transitive/build-tool|
|@babel/helper-string-parser|7.27.1|MIT|nested-transitive/build-tool|
|@babel/helper-string-parser|7.27.1|MIT|nested-transitive/build-tool|
|@babel/helper-string-parser|7.27.1|MIT|nested-transitive/build-tool|
|@babel/helper-string-parser|7.27.1|MIT|nested-transitive/build-tool|
|@babel/helper-string-parser|7.27.1|MIT|nested-transitive/build-tool|
|@babel/helper-string-parser|7.27.1|MIT|nested-transitive/build-tool|
|@babel/helper-string-parser|7.27.1|MIT|nested-transitive/build-tool|
|@babel/helper-validator-identifier|7.29.7|MIT|transitive/build-tool|
|@babel/helper-validator-identifier|7.28.5|MIT|nested-transitive/build-tool|
|@babel/helper-validator-identifier|7.28.5|MIT|nested-transitive/build-tool|
|@babel/helper-validator-identifier|7.28.5|MIT|nested-transitive/build-tool|
|@babel/helper-validator-identifier|7.28.5|MIT|nested-transitive/build-tool|
|@babel/helper-validator-identifier|7.28.5|MIT|nested-transitive/build-tool|
|@babel/helper-validator-identifier|7.28.5|MIT|nested-transitive/build-tool|
|@babel/helper-validator-identifier|7.28.5|MIT|nested-transitive/build-tool|
|@babel/helper-validator-identifier|7.28.5|MIT|nested-transitive/build-tool|
|@babel/helper-validator-identifier|7.28.5|MIT|nested-transitive/build-tool|
|@babel/helper-validator-identifier|7.28.5|MIT|nested-transitive/build-tool|
|@babel/helper-validator-identifier|7.28.5|MIT|nested-transitive/build-tool|
|@babel/helper-validator-option|7.27.1|MIT|transitive/build-tool|
|@babel/helpers|7.28.6|MIT|transitive/build-tool|
|@babel/parser|7.29.2|MIT|transitive/build-tool|
|@babel/parser|7.28.6|MIT|nested-transitive/build-tool|
|@babel/parser|7.28.6|MIT|nested-transitive/build-tool|
|@babel/parser|7.28.6|MIT|nested-transitive/build-tool|
|@babel/parser|7.28.6|MIT|nested-transitive/build-tool|
|@babel/parser|7.28.6|MIT|nested-transitive/build-tool|
|@babel/parser|7.29.8|MIT|nested-transitive/build-tool|
|@babel/parser|7.28.6|MIT|nested-transitive/build-tool|
|@babel/template|7.28.6|MIT|transitive/build-tool|
|@babel/traverse|7.29.0|MIT|transitive/build-tool|
|@babel/traverse|7.28.6|MIT|nested-transitive/build-tool|
|@babel/traverse|7.28.6|MIT|nested-transitive/build-tool|
|@babel/traverse|7.28.6|MIT|nested-transitive/build-tool|
|@babel/traverse|7.28.6|MIT|nested-transitive/build-tool|
|@babel/types|7.29.8|MIT|transitive/build-tool|
|@babel/types|7.28.6|MIT|nested-transitive/build-tool|
|@babel/types|7.28.6|MIT|nested-transitive/build-tool|
|@babel/types|7.28.6|MIT|nested-transitive/build-tool|
|@babel/types|7.28.6|MIT|nested-transitive/build-tool|
|@babel/types|7.28.6|MIT|nested-transitive/build-tool|
|@babel/types|7.28.6|MIT|nested-transitive/build-tool|
|@babel/types|7.28.6|MIT|nested-transitive/build-tool|
|@biomejs/biome|2.5.6|MIT OR Apache-2.0|frontend:devDependencies, emails:devDependencies|
|@biomejs/cli-win32-x64|2.5.6|MIT OR Apache-2.0|transitive/build-tool|
|@esbuild/win32-x64|0.28.1|MIT|transitive/build-tool|
|@floating-ui/core|1.7.3|MIT|transitive/build-tool|
|@floating-ui/dom|1.7.4|MIT|transitive/build-tool|
|@floating-ui/react-dom|2.1.6|MIT|transitive/build-tool|
|@floating-ui/utils|0.2.10|MIT|transitive/build-tool|
|@hey-api/codegen-core|0.8.2|MIT|transitive/build-tool|
|@hey-api/json-schema-ref-parser|1.4.2|MIT|transitive/build-tool|
|@hey-api/openapi-ts|0.97.3|MIT|frontend:devDependencies|
|@hey-api/shared|0.4.5|MIT|transitive/build-tool|
|@hey-api/spec-types|0.2.0|MIT|transitive/build-tool|
|@hey-api/types|0.1.4|MIT|transitive/build-tool|
|@hookform/resolvers|5.7.1|MIT|frontend:dependencies|
|@img/colour|1.1.0|MIT|transitive/build-tool|
|@img/sharp-win32-x64|0.34.5|Apache-2.0 AND LGPL-3.0-or-later|transitive/build-tool|
|@jridgewell/gen-mapping|0.3.13|MIT|transitive/build-tool|
|@jridgewell/remapping|2.3.5|MIT|transitive/build-tool|
|@jridgewell/resolve-uri|3.1.2|MIT|transitive/build-tool|
|@jridgewell/sourcemap-codec|1.5.5|MIT|transitive/build-tool|
|@jridgewell/trace-mapping|0.3.31|MIT|transitive/build-tool|
|@jsdevtools/ono|7.1.3|MIT|transitive/build-tool|
|@lukeed/ms|2.0.2|MIT|transitive/build-tool|
|@next/env|16.2.6|MIT|transitive/build-tool|
|@next/swc-win32-x64-msvc|16.2.6|MIT|transitive/build-tool|
|@oxc-project/types|0.156.0|MIT|transitive/build-tool|
|@playwright/test|1.62.1|Apache-2.0|frontend:devDependencies|
|@radix-ui/number|1.1.3|MIT|transitive/build-tool|
|@radix-ui/primitive|1.1.7|MIT|transitive/build-tool|
|@radix-ui/react-arrow|1.1.15|MIT|transitive/build-tool|
|@radix-ui/react-avatar|1.2.6|MIT|frontend:dependencies|
|@radix-ui/react-checkbox|1.3.11|MIT|frontend:dependencies|
|@radix-ui/react-collection|1.1.15|MIT|transitive/build-tool|
|@radix-ui/react-compose-refs|1.1.5|MIT|transitive/build-tool|
|@radix-ui/react-context|1.2.2|MIT|transitive/build-tool|
|@radix-ui/react-dialog|1.1.23|MIT|frontend:dependencies|
|@radix-ui/react-direction|1.1.4|MIT|transitive/build-tool|
|@radix-ui/react-dismissable-layer|1.1.19|MIT|transitive/build-tool|
|@radix-ui/react-dropdown-menu|2.1.24|MIT|frontend:dependencies|
|@radix-ui/react-focus-guards|1.1.6|MIT|transitive/build-tool|
|@radix-ui/react-focus-scope|1.1.16|MIT|transitive/build-tool|
|@radix-ui/react-id|1.1.4|MIT|transitive/build-tool|
|@radix-ui/react-label|2.1.15|MIT|frontend:dependencies|
|@radix-ui/react-menu|2.1.24|MIT|transitive/build-tool|
|@radix-ui/react-popper|1.3.7|MIT|transitive/build-tool|
|@radix-ui/react-portal|1.1.17|MIT|transitive/build-tool|
|@radix-ui/react-presence|1.1.10|MIT|transitive/build-tool|
|@radix-ui/react-primitive|2.1.10|MIT|transitive/build-tool|
|@radix-ui/react-radio-group|1.4.7|MIT|frontend:dependencies|
|@radix-ui/react-roving-focus|1.1.19|MIT|transitive/build-tool|
|@radix-ui/react-scroll-area|1.2.18|MIT|frontend:dependencies|
|@radix-ui/react-select|2.3.7|MIT|frontend:dependencies|
|@radix-ui/react-separator|1.1.15|MIT|frontend:dependencies|
|@radix-ui/react-slot|1.3.3|MIT|frontend:dependencies|
|@radix-ui/react-tabs|1.1.21|MIT|frontend:dependencies|
|@radix-ui/react-tooltip|1.2.16|MIT|frontend:dependencies|
|@radix-ui/react-use-callback-ref|1.1.4|MIT|transitive/build-tool|
|@radix-ui/react-use-controllable-state|1.2.6|MIT|transitive/build-tool|
|@radix-ui/react-use-effect-event|0.0.5|MIT|transitive/build-tool|
|@radix-ui/react-use-is-hydrated|0.1.3|MIT|transitive/build-tool|
|@radix-ui/react-use-layout-effect|1.1.4|MIT|transitive/build-tool|
|@radix-ui/react-use-previous|1.1.4|MIT|transitive/build-tool|
|@radix-ui/react-use-rect|1.1.4|MIT|transitive/build-tool|
|@radix-ui/react-use-size|1.1.4|MIT|transitive/build-tool|
|@radix-ui/react-visually-hidden|1.2.11|MIT|transitive/build-tool|
|@radix-ui/rect|1.1.3|MIT|transitive/build-tool|
|@react-email/body|0.3.0|MIT|transitive/build-tool|
|@react-email/button|0.2.1|MIT|transitive/build-tool|
|@react-email/code-block|0.2.1|MIT|transitive/build-tool|
|@react-email/code-inline|0.0.6|MIT|transitive/build-tool|
|@react-email/column|0.0.14|MIT|transitive/build-tool|
|@react-email/components|1.0.12|MIT|emails:dependencies|
|@react-email/container|0.0.16|MIT|transitive/build-tool|
|@react-email/font|0.0.10|MIT|transitive/build-tool|
|@react-email/head|0.0.13|MIT|transitive/build-tool|
|@react-email/heading|0.0.16|MIT|transitive/build-tool|
|@react-email/hr|0.0.12|MIT|transitive/build-tool|
|@react-email/html|0.0.12|MIT|transitive/build-tool|
|@react-email/img|0.0.12|MIT|transitive/build-tool|
|@react-email/link|0.0.13|MIT|transitive/build-tool|
|@react-email/markdown|0.0.18|MIT|transitive/build-tool|
|@react-email/preview|0.0.14|MIT|transitive/build-tool|
|@react-email/render|2.0.6|MIT|transitive/build-tool|
|@react-email/render|2.1.0|MIT|nested-transitive/build-tool|
|@react-email/row|0.0.13|MIT|transitive/build-tool|
|@react-email/section|0.0.17|MIT|transitive/build-tool|
|@react-email/tailwind|2.0.7|MIT|transitive/build-tool|
|@react-email/text|0.1.6|MIT|transitive/build-tool|
|@react-email/ui|6.9.1|MIT|emails:devDependencies|
|@rolldown/binding-win32-x64-msvc|1.2.19|MIT|transitive/build-tool|
|@rolldown/pluginutils|1.0.1|MIT|transitive/build-tool|
|@selderee/plugin-htmlparser2|0.11.0|MIT|transitive/build-tool|
|@socket.io/component-emitter|3.1.2|MIT|transitive/build-tool|
|@standard-schema/utils|0.3.0|MIT|transitive/build-tool|
|@swc/core|1.15.47|Apache-2.0|transitive/build-tool|
|@swc/core-win32-x64-msvc|1.15.47|Apache-2.0 AND MIT|transitive/build-tool|
|@swc/counter|0.1.3|Apache-2.0|transitive/build-tool|
|@swc/helpers|0.5.15|Apache-2.0|transitive/build-tool|
|@swc/types|0.1.28|Apache-2.0|transitive/build-tool|
|@tailwindcss/node|4.3.3|MIT|transitive/build-tool|
|@tailwindcss/oxide|4.3.3|MIT|transitive/build-tool|
|@tailwindcss/oxide-win32-x64-msvc|4.3.3|MIT|transitive/build-tool|
|@tailwindcss/vite|4.3.3|MIT|frontend:dependencies|
|@tanstack/history|1.162.0|MIT|transitive/build-tool|
|@tanstack/query-core|5.101.4|MIT|transitive/build-tool|
|@tanstack/query-devtools|5.101.4|MIT|transitive/build-tool|
|@tanstack/react-query|5.101.4|MIT|frontend:dependencies|
|@tanstack/react-query-devtools|5.101.4|MIT|frontend:dependencies|
|@tanstack/react-router|1.170.18|MIT|frontend:dependencies|
|@tanstack/react-router-devtools|1.167.0|MIT|frontend:dependencies|
|@tanstack/react-store|0.9.3|MIT|transitive/build-tool|
|@tanstack/react-table|8.21.3|MIT|frontend:dependencies|
|@tanstack/router-core|1.171.15|MIT|transitive/build-tool|
|@tanstack/router-devtools|1.167.0|MIT|frontend:devDependencies|
|@tanstack/router-devtools-core|1.168.0|MIT|transitive/build-tool|
|@tanstack/router-generator|1.167.21|MIT|transitive/build-tool|
|@tanstack/router-plugin|1.168.23|MIT|frontend:devDependencies|
|@tanstack/router-utils|1.162.2|MIT|transitive/build-tool|
|@tanstack/store|0.9.3|MIT|transitive/build-tool|
|@tanstack/table-core|8.21.3|MIT|transitive/build-tool|
|@tanstack/virtual-file-routes|1.162.0|MIT|transitive/build-tool|
|@types/cors|2.8.19|MIT|transitive/build-tool|
|@types/json-schema|7.0.15|MIT|transitive/build-tool|
|@types/node|26.1.2|MIT|frontend:devDependencies|
|@types/node|25.9.2|MIT|nested-transitive/build-tool|
|@types/node|25.9.2|MIT|nested-transitive/build-tool|
|@types/node|25.9.2|MIT|nested-transitive/build-tool|
|@types/react|19.2.18|MIT|frontend:devDependencies, emails:devDependencies|
|@types/react-dom|19.2.4|MIT|frontend:devDependencies, emails:devDependencies|
|@types/ws|8.18.1|MIT|transitive/build-tool|
|@vitejs/plugin-react-swc|4.3.3|MIT|frontend:devDependencies|
|accepts|1.3.8|MIT|transitive/build-tool|
|agent-base|6.0.2|MIT|transitive/build-tool|
|ajv|8.20.0|MIT|transitive/build-tool|
|ajv-formats|3.0.1|MIT|transitive/build-tool|
|ansi-colors|4.1.3|MIT|transitive/build-tool|
|ansis|4.2.0|ISC|transitive/build-tool|
|argparse|2.0.1|Python-2.0|transitive/build-tool|
|aria-hidden|1.2.6|MIT|transitive/build-tool|
|asynckit|0.4.0|MIT|transitive/build-tool|
|atomically|2.1.1|MIT|transitive/build-tool|
|axios|1.20.0|MIT|frontend:dependencies|
|babel-dead-code-elimination|1.0.12|MIT|transitive/build-tool|
|balanced-match|4.0.4|MIT|transitive/build-tool|
|base64id|2.0.0|MIT|transitive/build-tool|
|baseline-browser-mapping|2.11.12|Apache-2.0|transitive/build-tool|
|baseline-browser-mapping|2.9.16|Apache-2.0|nested-transitive/build-tool|
|brace-expansion|5.0.9|MIT|transitive/build-tool|
|browserslist|4.28.1|MIT|transitive/build-tool|
|bundle-name|4.1.0|MIT|transitive/build-tool|
|c12|3.3.4|MIT|transitive/build-tool|
|call-bind-apply-helpers|1.0.2|MIT|transitive/build-tool|
|caniuse-lite|1.0.30001765|CC-BY-4.0|transitive/build-tool|
|chokidar|4.0.3|MIT|transitive/build-tool|
|chokidar|5.0.0|MIT|nested-transitive/build-tool|
|citty|0.2.2|MIT|transitive/build-tool|
|class-variance-authority|0.7.1|Apache-2.0|frontend:dependencies|
|client-only|0.0.1|MIT|transitive/build-tool|
|clsx|2.1.1|MIT|frontend:dependencies|
|color-support|1.1.3|ISC|transitive/build-tool|
|combined-stream|1.0.8|MIT|transitive/build-tool|
|commander|13.1.0|MIT|transitive/build-tool|
|commander|14.0.3|MIT|nested-transitive/build-tool|
|conf|15.1.0|MIT|transitive/build-tool|
|confbox|0.2.4|MIT|transitive/build-tool|
|convert-source-map|2.0.0|MIT|transitive/build-tool|
|cookie|0.7.2|MIT|transitive/build-tool|
|cookie-es|3.1.1|MIT|transitive/build-tool|
|cors|2.8.6|MIT|transitive/build-tool|
|cross-spawn|7.0.6|MIT|transitive/build-tool|
|css-tree|3.2.1|MIT|transitive/build-tool|
|csstype|3.2.3|MIT|transitive/build-tool|
|debounce|2.2.0|MIT|transitive/build-tool|
|debounce-fn|6.0.0|MIT|transitive/build-tool|
|debug|4.4.3|MIT|transitive/build-tool|
|deepmerge|4.3.1|MIT|transitive/build-tool|
|default-browser|5.4.0|MIT|transitive/build-tool|
|default-browser-id|5.0.1|MIT|transitive/build-tool|
|define-lazy-prop|3.0.0|MIT|transitive/build-tool|
|defu|6.1.7|MIT|transitive/build-tool|
|delayed-stream|1.0.0|MIT|transitive/build-tool|
|destr|2.0.5|MIT|transitive/build-tool|
|detect-libc|2.1.2|Apache-2.0|transitive/build-tool|
|detect-node-es|1.1.0|MIT|transitive/build-tool|
|diff|8.0.3|BSD-3-Clause|transitive/build-tool|
|dom-serializer|2.0.0|MIT|transitive/build-tool|
|domelementtype|2.3.0|BSD-2-Clause|transitive/build-tool|
|domhandler|5.0.3|BSD-2-Clause|transitive/build-tool|
|domutils|3.2.2|BSD-2-Clause|transitive/build-tool|
|dot-prop|10.2.0|MIT|transitive/build-tool|
|dotenv|17.4.2|BSD-2-Clause|frontend:devDependencies|
|dotenv|16.6.1|BSD-2-Clause|nested-transitive/build-tool|
|dunder-proto|1.0.1|MIT|transitive/build-tool|
|electron-to-chromium|1.5.267|ISC|transitive/build-tool|
|emails|0.1.0|UNKNOWN|transitive/build-tool|
|engine.io|6.6.9|MIT|transitive/build-tool|
|engine.io-parser|5.2.3|MIT|transitive/build-tool|
|enhanced-resolve|5.24.5|MIT|transitive/build-tool|
|entities|4.5.0|BSD-2-Clause|transitive/build-tool|
|env-paths|3.0.0|MIT|transitive/build-tool|
|es-define-property|1.0.1|MIT|transitive/build-tool|
|es-errors|1.3.0|MIT|transitive/build-tool|
|es-object-atoms|1.1.1|MIT|transitive/build-tool|
|es-set-tostringtag|2.1.0|MIT|transitive/build-tool|
|esbuild|0.28.1|MIT|transitive/build-tool|
|escalade|3.2.0|MIT|transitive/build-tool|
|exsolve|1.1.0|MIT|transitive/build-tool|
|fast-deep-equal|3.1.3|MIT|transitive/build-tool|
|fast-uri|3.1.5|BSD-3-Clause|transitive/build-tool|
|fdir|6.5.0|MIT|transitive/build-tool|
|follow-redirects|1.16.0|MIT|transitive/build-tool|
|form-data|4.0.6|MIT|frontend:dependencies|
|frontend|0.0.0|UNKNOWN|transitive/build-tool|
|function-bind|1.1.2|MIT|transitive/build-tool|
|gensync|1.0.0-beta.2|MIT|transitive/build-tool|
|get-intrinsic|1.3.0|MIT|transitive/build-tool|
|get-nonce|1.0.1|MIT|transitive/build-tool|
|get-proto|1.0.1|MIT|transitive/build-tool|
|get-tsconfig|4.14.0|MIT|transitive/build-tool|
|giget|3.3.0|MIT|transitive/build-tool|
|glob|13.0.6|BlueOak-1.0.0|transitive/build-tool|
|goober|2.1.18|MIT|transitive/build-tool|
|gopd|1.2.0|MIT|transitive/build-tool|
|graceful-fs|4.2.11|ISC|transitive/build-tool|
|has-symbols|1.1.0|MIT|transitive/build-tool|
|has-tostringtag|1.0.2|MIT|transitive/build-tool|
|hasown|2.0.4|MIT|transitive/build-tool|
|hasown|2.0.2|MIT|nested-transitive/build-tool|
|hasown|2.0.2|MIT|nested-transitive/build-tool|
|html-to-text|9.0.5|MIT|transitive/build-tool|
|html5parser|3.0.0|MIT|transitive/build-tool|
|htmlparser2|8.0.2|MIT|transitive/build-tool|
|https-proxy-agent|5.0.1|MIT|transitive/build-tool|
|is-docker|3.0.0|MIT|transitive/build-tool|
|is-in-ssh|1.0.0|MIT|transitive/build-tool|
|is-inside-container|1.0.0|MIT|transitive/build-tool|
|is-unicode-supported|2.1.0|MIT|transitive/build-tool|
|is-wsl|3.1.0|MIT|transitive/build-tool|
|isbot|5.1.33|Unlicense|transitive/build-tool|
|isexe|2.0.0|ISC|transitive/build-tool|
|jiti|2.6.1|MIT|transitive/build-tool|
|jiti|2.7.0|MIT|nested-transitive/build-tool|
|jiti|2.7.0|MIT|nested-transitive/build-tool|
|js-tokens|4.0.0|MIT|transitive/build-tool|
|js-yaml|4.1.1|MIT|transitive/build-tool|
|jsesc|3.1.0|MIT|transitive/build-tool|
|json-schema-traverse|1.0.0|MIT|transitive/build-tool|
|json-schema-typed|8.0.2|BSD-2-Clause|transitive/build-tool|
|json5|2.2.3|MIT|transitive/build-tool|
|kleur|3.0.3|MIT|transitive/build-tool|
|leac|0.6.0|MIT|transitive/build-tool|
|lightningcss|1.33.0|MPL-2.0|transitive/build-tool|
|lightningcss|1.32.0|MPL-2.0|nested-transitive/build-tool|
|lightningcss-win32-x64-msvc|1.33.0|MPL-2.0|transitive/build-tool|
|lightningcss-win32-x64-msvc|1.32.0|MPL-2.0|nested-transitive/build-tool|
|log-symbols|7.0.1|MIT|transitive/build-tool|
|lru-cache|11.5.2|BlueOak-1.0.0|transitive/build-tool|
|lru-cache|5.1.1|ISC|nested-transitive/build-tool|
|lucide-react|1.28.0|ISC|frontend:dependencies|
|magic-string|0.30.21|MIT|transitive/build-tool|
|marked|15.0.12|MIT|transitive/build-tool|
|math-intrinsics|1.1.0|MIT|transitive/build-tool|
|mdn-data|2.27.1|CC0-1.0|transitive/build-tool|
|mime-db|1.54.0|MIT|transitive/build-tool|
|mime-db|1.52.0|MIT|nested-transitive/build-tool|
|mime-db|1.52.0|MIT|nested-transitive/build-tool|
|mime-types|3.0.2|MIT|transitive/build-tool|
|mime-types|2.1.35|MIT|nested-transitive/build-tool|
|mime-types|2.1.35|MIT|nested-transitive/build-tool|
|mimic-function|5.0.1|MIT|transitive/build-tool|
|minimatch|10.2.6|BlueOak-1.0.0|transitive/build-tool|
|minimist|1.2.8|MIT|transitive/build-tool|
|minipass|7.1.3|BlueOak-1.0.0|transitive/build-tool|
|ms|2.1.3|MIT|transitive/build-tool|
|nanoid|3.3.18|MIT|transitive/build-tool|
|nanoid|3.3.12|MIT|nested-transitive/build-tool|
|negotiator|0.6.3|MIT|transitive/build-tool|
|next|16.2.6|MIT|transitive/build-tool|
|next-themes|0.4.6|MIT|frontend:dependencies|
|node-releases|2.0.27|MIT|transitive/build-tool|
|normalize-path|3.0.0|MIT|transitive/build-tool|
|nypm|0.6.6|MIT|transitive/build-tool|
|object-assign|4.1.1|MIT|transitive/build-tool|
|ohash|2.0.11|MIT|transitive/build-tool|
|open|11.0.0|MIT|transitive/build-tool|
|parseley|0.12.1|MIT|transitive/build-tool|
|path-key|3.1.1|MIT|transitive/build-tool|
|path-scurry|2.0.2|BlueOak-1.0.0|transitive/build-tool|
|pathe|2.0.3|MIT|transitive/build-tool|
|peberminta|0.9.0|MIT|transitive/build-tool|
|perfect-debounce|2.1.0|MIT|transitive/build-tool|
|picocolors|1.1.1|ISC|transitive/build-tool|
|picomatch|4.0.5|MIT|transitive/build-tool|
|picomatch|4.0.3|MIT|nested-transitive/build-tool|
|picomatch|4.0.4|MIT|nested-transitive/build-tool|
|picomatch|4.0.3|MIT|nested-transitive/build-tool|
|picospinner|3.1.2|MIT|transitive/build-tool|
|pkg-types|2.3.1|MIT|transitive/build-tool|
|playwright|1.62.1|Apache-2.0|transitive/build-tool|
|playwright-core|1.62.1|Apache-2.0|transitive/build-tool|
|postcss|8.5.26|MIT|transitive/build-tool|
|postcss|8.4.31|MIT|nested-transitive/build-tool|
|powershell-utils|0.1.0|MIT|transitive/build-tool|
|prettier|3.8.0|MIT|transitive/build-tool|
|prismjs|1.30.0|MIT|transitive/build-tool|
|prompts|2.4.2|MIT|transitive/build-tool|
|proxy-from-env|2.1.0|MIT|transitive/build-tool|
|rc9|3.0.1|MIT|transitive/build-tool|
|react|19.2.8|MIT|frontend:dependencies, emails:dependencies|
|react-dom|19.2.8|MIT|frontend:dependencies, emails:dependencies|
|react-email|6.9.1|MIT|emails:dependencies|
|react-error-boundary|6.1.2|MIT|frontend:dependencies|
|react-hook-form|7.84.0|MIT|frontend:dependencies|
|react-icons|5.7.0|MIT|frontend:dependencies|
|react-remove-scroll|2.7.2|MIT|transitive/build-tool|
|react-remove-scroll-bar|2.3.8|MIT|transitive/build-tool|
|react-style-singleton|2.2.3|MIT|transitive/build-tool|
|readdirp|4.1.2|MIT|transitive/build-tool|
|readdirp|5.0.0|MIT|nested-transitive/build-tool|
|require-from-string|2.0.2|MIT|transitive/build-tool|
|resolve-pkg-maps|1.0.0|MIT|transitive/build-tool|
|rolldown|1.2.19|MIT|transitive/build-tool|
|run-applescript|7.1.0|MIT|transitive/build-tool|
|scheduler|0.27.0|MIT|transitive/build-tool|
|selderee|0.11.0|MIT|transitive/build-tool|
|semver|7.7.4|ISC|transitive/build-tool|
|semver|6.3.1|ISC|nested-transitive/build-tool|
|semver|6.3.1|ISC|nested-transitive/build-tool|
|seroval|1.5.4|MIT|transitive/build-tool|
|seroval-plugins|1.5.4|MIT|transitive/build-tool|
|sharp|0.34.5|Apache-2.0|transitive/build-tool|
|shebang-command|2.0.0|MIT|transitive/build-tool|
|shebang-regex|3.0.0|MIT|transitive/build-tool|
|sisteransi|1.0.5|MIT|transitive/build-tool|
|socket.io|4.8.3|MIT|transitive/build-tool|
|socket.io-adapter|2.5.8|MIT|transitive/build-tool|
|socket.io-parser|4.2.7|MIT|transitive/build-tool|
|sonner|2.0.7|MIT|frontend:dependencies|
|source-map-js|1.2.1|BSD-3-Clause|transitive/build-tool|
|strip-bom|3.0.0|MIT|transitive/build-tool|
|stubborn-fs|2.0.0|MIT|transitive/build-tool|
|stubborn-utils|1.0.2|MIT|transitive/build-tool|
|styled-jsx|5.1.6|MIT|transitive/build-tool|
|tagged-tag|1.0.0|MIT|transitive/build-tool|
|tailwind-merge|3.6.0|MIT|frontend:dependencies|
|tailwindcss|4.3.3|MIT|frontend:dependencies|
|tailwindcss|4.3.0|MIT|nested-transitive/build-tool|
|tailwindcss|4.3.0|MIT|nested-transitive/build-tool|
|tapable|2.3.3|MIT|transitive/build-tool|
|tinyexec|1.3.0|MIT|transitive/build-tool|
|tinyglobby|0.2.17|MIT|transitive/build-tool|
|tinyglobby|0.2.15|MIT|nested-transitive/build-tool|
|tsconfig-paths|4.2.0|MIT|transitive/build-tool|
|tslib|2.8.1|0BSD|transitive/build-tool|
|tw-animate-css|1.4.0|MIT|frontend:devDependencies|
|type-fest|5.8.0|(MIT OR CC0-1.0)|transitive/build-tool|
|typescript|6.0.3|Apache-2.0|frontend:devDependencies|
|uint8array-extras|1.5.0|MIT|transitive/build-tool|
|undici-types|8.3.0|MIT|transitive/build-tool|
|undici-types|7.24.6|MIT|nested-transitive/build-tool|
|undici-types|7.24.6|MIT|nested-transitive/build-tool|
|undici-types|7.24.6|MIT|nested-transitive/build-tool|
|unplugin|3.0.0|MIT|transitive/build-tool|
|update-browserslist-db|1.2.3|MIT|transitive/build-tool|
|use-callback-ref|1.3.3|MIT|transitive/build-tool|
|use-sidecar|1.1.3|MIT|transitive/build-tool|
|use-sync-external-store|1.6.0|MIT|transitive/build-tool|
|vary|1.1.2|MIT|transitive/build-tool|
|vite|8.2.4|MIT|frontend:devDependencies|
|webpack-virtual-modules|0.6.2|MIT|transitive/build-tool|
|when-exit|2.1.5|MIT|transitive/build-tool|
|which|2.0.2|ISC|transitive/build-tool|
|ws|8.21.1|MIT|transitive/build-tool|
|wsl-utils|0.3.1|MIT|transitive/build-tool|
|yallist|3.1.1|ISC|transitive/build-tool|
|yoctocolors|2.2.0|MIT|transitive/build-tool|
|zod|4.6.6|MIT|frontend:dependencies|
|zod|4.4.3|MIT|nested-transitive/build-tool|
|zod|4.4.3|MIT|nested-transitive/build-tool|
