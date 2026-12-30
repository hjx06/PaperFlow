# 0.1.0 接口

开发环境可从前端同源路径或 http://127.0.0.1:8000 调用。三个接口都是公开 GET，无请求体、路径参数或必填查询参数。交互文档位于 /docs，规范位于 /openapi.json。

|路径|成功|失败|
|---|---|---|
|/api/v1/health|200，应用可响应|进程不可达时无 HTTP 响应|
|/api/v1/health/db|200，数据库执行 SELECT 1 成功|503，未配置、连接异常或超时|
|/api/v1/system/info|200，返回状态、公开名称、版本与环境|500，未处理的内部异常|

健康检查实测响应如下，两个健康接口使用相同的数据结构。

```json
{"code":0,"message":"操作成功","data":{"status":"ok"},"request_id":"28739b2404634896b0bfedf6e6bc4956"}
```

系统信息实测响应如下。

```json
{"code":0,"message":"操作成功","data":{"status":"ok","name":"PaperFlow","version":"0.1.0","environment":"development"},"request_id":"87586ea21d5a42429505bc03c83040be"}
```

数据库失败时返回以下格式，示例中的 request_id 为占位符。

```json
{"code":10503,"message":"数据库未配置或连接失败","data":null,"request_id":"<request_id>"}
```

响应头 X-Request-ID 与响应体标识一致。HTTP 异常码为 10000 加状态码，参数校验错误为 422 / 10001，内部异常为 500 / 20000。后续 PDF、下载和 SSE 使用各自的媒体类型。
