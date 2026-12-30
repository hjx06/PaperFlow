# PaperFlow API 0.2.0

开发代理与后端共用前缀 /api/v1。以下路径省略前缀。交互文档位于 http://127.0.0.1:8000/docs，完整类型、必填字段和返回结构见 /openapi.json。共 20 个操作，其中 17 个由第二阶段增加。

## 调用规则

普通接口返回 code、message、data 和 request_id，后者与 X-Request-ID 一致。成功 code 为 0。HTTP 异常 code 为 10000 加状态码，参数校验失败为 422 / 10001，内部异常为 500 / 20000。认证失败返回 401，权限不足或来源不受信任返回 403，资源不存在返回 404，重复注册和自禁用返回 409，图片超限返回 413，过于频繁返回 429。错误 data 为 null。

认证模块的四个 POST 需要可信浏览器 Origin，默认允许 http://localhost:5173、http://127.0.0.1:5173 和同源 Swagger。前端经 Vite 代理调用，直接使用 HTTP 客户端时需带 Origin 并保存 Cookie。个人中心、管理后台和 GET /auth/me 使用 Authorization Bearer。管理员接口还会依据数据库角色检查权限。

## 公开服务

|方法与路径|说明|
|---|---|
|GET /health|应用健康检查，成功返回 status=ok|
|GET /health/db|执行 SELECT 1，未配置或失败返回 503|
|GET /system/info|公开名称、版本、环境和状态|

实测系统信息响应如下。

```json
{"code":0,"message":"操作成功","data":{"status":"ok","name":"PaperFlow","version":"0.2.0","environment":"development"},"request_id":"43887184a7f1498386467d5238b16778"}
```

## 认证

|方法与路径|请求数据|成功时的 data|
|---|---|---|
|POST /auth/register|username、email、password，不允许角色等额外字段|201，公开给本人的资料 Person|
|POST /auth/login|account 为用户名或邮箱，password、可选 remember|access_token、user、settings，同时设置 pf_refresh|
|POST /auth/refresh|无正文，自动携带刷新 Cookie|轮换 Cookie 并返回登录结构，缺少 Cookie 返回 null，失效返回 401|
|POST /auth/logout|无正文，携带 Cookie 和当前 Bearer|撤销当前会话，清除 Cookie，返回 null|
|GET /auth/me|无|user 和 settings，供前端核对身份|

用户名以英文字母开头，3 至 32 位字母、数字或下划线。邮箱验证后转小写。密码为 8 至 128 位，包含字母和数字。确认密码在浏览器内比对。Person 包括 id、username、email、nickname、bio、avatar、role、is_active、created_at、last_login_at。时间按 UTC 存储，前端转换为本地时间。

## 个人中心

|方法与路径|请求数据|成功时的 data|
|---|---|---|
|GET /users/me|无|Person，区别于同时返回偏好的 /auth/me|
|PATCH /users/me|nickname 最长 64、bio 最长 300，按提供字段更新|更新后的 Person|
|PUT /users/me/password|current_password 和 new_password|撤销全部会话，返回 null|
|POST /users/me/avatar|multipart/form-data 的 file 字段，静态 JPG、PNG 或 WebP，最多 3 MiB、每边最多 4096 像素|更新后的 Person|
|DELETE /users/me/avatar|无|恢复默认头像后的 Person|
|GET /users/me/avatar/{name}|资料中的随机文件名，限本人或管理员|直接返回 256×256 WebP 文件|
|GET /users/me/settings|无|theme 和 compact|
|PATCH /users/me/settings|theme 为 light、dark、system，compact 为默认折叠导航的布尔值|保存后的偏好|

例如向 PATCH /users/me/settings 提交以下 JSON，可跟随系统主题并默认展开侧边栏。

```json
{"theme":"system","compact":false}
```

## 管理员

|方法与路径|请求数据|成功时的 data|
|---|---|---|
|GET /admin/statistics|无|total、active、disabled、recent，recent 按滚动七天计算|
|GET /admin/users|可选 q 搜索用户名或邮箱、role 为 admin 或 user、active 为布尔值、page 从 1 起、size 默认 10 最大 50|total 和 items，按 ID 降序|
|GET /admin/users/{id}|路径中的用户 ID|Person|
|PATCH /admin/users/{id}/status|is_active 布尔值|更新后的 Person，禁用时撤销会话|

没有开放管理员注册、用户角色变更、第三方登录或永久删除接口。
