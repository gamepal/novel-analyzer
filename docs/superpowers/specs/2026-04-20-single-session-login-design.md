# Single-Session Login Design

**Date:** 2026-04-20
**Topic:** 单会话登录 + 主动踢下线
**Status:** Draft for review

## Goal

同一账号在新设备登录成功后，服务端立即让旧设备的会话失效，并通过全站 WebSocket 主动通知把旧设备踢下线（展示模态 → 清 token → 跳登录）。同一浏览器重复登录视为新会话，同样互踢。

## Non-Goals

- 不做"我的登录设备"管理界面
- 不做管理员主动踢人 API（预留 `services/session.revoke()` 钩子即可）
- 不改变现有 `/ws/tasks/{task_id}` 任务进度 WS 的业务行为（仅加一次 sid 校验）
- 不新增 `sessions` 数据库表

## Requirements

1. 新设备 login 成功后，旧设备的 access token **和** refresh token 同时失效。
2. 旧设备必须在近实时（<1s 典型值）收到踢下线通知并跳转，不允许仅依赖下一次 REST 请求被动触发。
3. 旧设备被踢时必须弹出模态（"您已在另一台设备登录"），用户确认后再跳登录页。
4. 同浏览器触发 login 同样互踢（"一次 login 一个活跃 session"）。
5. Redis 不可达必须让登录和鉴权都直接失败，不降级放行。

## Architecture

```
┌────────────────┐   login / refresh     ┌──────────────────┐
│  Frontend      │ ─────────────────────▶│  FastAPI         │
│ (Next.js)      │                       │  /api/auth       │
│                │                       │                  │
│  - token       │◀──── session_revoked ─│  get_current_user│
│  - /ws/user    │                       │  /ws/user        │
└────────────────┘                       └────────┬─────────┘
        ▲                                         │
        │ WS close 4401                           │ GET/SET sid
        │ + {type:session_revoked} 帧             │ PUBLISH revoke
        │                                         ▼
        │                                ┌──────────────────┐
        └────────────────────────────────│  Redis           │
                                         │  session:{uid}   │
                                         │  user:{uid}:events (pubsub) │
                                         └──────────────────┘
```

三层改造：

1. **JWT + 会话仲裁层**：access/refresh token 均新增 `sid` 声明；`get_current_user` 与 WS 握手均要求 `token.sid == redis.session:{uid}.sid`。
2. **登录踢人层**：`POST /api/auth/login` 生成新 `sid`，原子覆盖 Redis，向 `user:{uid}:events` pubsub 广播 `{type:"session_revoked", sid:<old_sid>}`。
3. **旧设备感知层**：前端登录后建立全站 `/ws/user`；收到 `session_revoked` 帧 → 模态 → 清 token → 跳登录；WS 4401 close 不自动重连。

### 改动文件

**后端（新增）**
- `backend/app/services/session.py` — Redis 会话封装（create/verify/revoke/broadcast）
- `backend/app/ws/user.py` — `/ws/user` 全站 WS 端点

**后端（修改）**
- `backend/app/auth.py` — JWT 加 `sid` 声明
- `backend/app/api/auth.py` — login/refresh/signout 联动 session 服务
- `backend/app/api/deps.py` — 鉴权路径校验 sid
- `backend/app/ws/progress.py` — 握手加 sid 校验（共享 verify_session helper）
- `backend/app/main.py` — 挂载 `/ws/user` 路由

**前端（新增）**
- `frontend/src/lib/auth.ts` — token 存取 + refresh 单飞封装
- `frontend/src/lib/session.ts` — 全站 WS 客户端（单例 + 退避重连）
- `frontend/src/components/SessionWatcher.tsx` — 挂载 WS、监听 revoke 事件
- `frontend/src/components/SessionRevokedModal.tsx` — 踢下线模态

**前端（修改）**
- `frontend/src/app/layout.tsx` — 根节点挂 `<SessionWatcher />`
- `frontend/src/lib/api.ts` — 401 分流（session_revoked vs token 过期）
- `frontend/src/app/login/page.tsx` — 同时保存 access_token 与 refresh_token

## Data Model

### Redis 键

| Key | Type | Value | TTL | 用途 |
|---|---|---|---|---|
| `session:{user_id}` | Hash | `{sid, issued_at, ip, ua}` | = refresh 周期（默认 7 天） | 唯一活跃 session |
| `user:{user_id}:events` | Pub/Sub channel | JSON `{type, sid, ts}` | 非持久 | 踢下线广播 |

- `ip`/`ua` 仅写入、本期不读；为未来"登录设备管理"预留。
- TTL 兜底，正常路径由登录覆盖。

### JWT 声明

Access / refresh token 均新增 `sid`：

```json
{"sub": "<user_id>", "role": "...", "type": "access|refresh", "sid": "<uuid>", "exp": ...}
```

同一次 login 下发的 access 与 refresh 的 `sid` 必须一致。

### 401 分流

| 条件 | HTTP | detail |
|---|---|---|
| JWT 签名/过期失败 | 401 | `invalid_token` |
| JWT 有效但 Redis 无会话 / sid 不匹配 | 401 | `session_revoked` |
| Redis 不可达 | 503 | `session_unavailable` |

前端根据 `detail` 分流：
- `invalid_token` → 走 refresh；refresh 再失败则触发 revocation handler
- `session_revoked` → 触发 revocation handler（即弹模态，与 WS 共用同一入口）
- `session_unavailable` → toast 提示重试，不清 token

## Login Flow

### 时序

```
旧设备 A             Backend              Redis              新设备 B
   │ ... 在线 ...    │                    │  POST /login     │
   │                    │◀──────────────────────────────────│
   │               verify_password()       │                  │
   │               new_sid = uuid4()       │                  │
   │                    │   HGET old_sid   │                  │
   │                    │─────────────────▶│                  │
   │                    │◀─────────────────│                  │
   │                    │   HSET new_sid + EXPIRE 7d          │
   │                    │─────────────────▶│                  │
   │                    │  PUBLISH user:{uid}:events          │
   │                    │  {type:"session_revoked",sid:old_sid}│
   │                    │─────────────────▶│                  │
   │                    │  200 {access, refresh} 含 new_sid   │
   │                    │────────────────────────────────────▶│
   │◀── pubsub → WS frame {session_revoked} ─┤                │
   │  WS close 4401                          │                │
   │  前端：模态 → 清 token → 跳 /login      │                │
```

### 关键实现点

- **顺序**：`HSET` → `PUBLISH` 严格此序。反之会出现短暂"旧 sid 仍有效"窗口。
- **原子性**：`HSET` 单命令原子，不需要 Lua。旧 sid 在 PUBLISH 之前通过 `HGET` 获取用于广播载荷。
- **带旧 sid 广播**：WS 端只 close `token.sid == msg.sid` 的连接，避免新登录设备被自己广播的消息踢掉。
- **Signout**：`DEL session:{uid}` + `PUBLISH session_revoked(sid=current_sid)`。当前设备前端主动 close WS(1000) 并清 token。

### 并发分析

- **A、B 同时 login**：后到者 HSET 覆盖；两端都发 pubsub，WS 仅 close sid 匹配的连接；最终一致于最后写入者。
- **旧设备 revoke 未达前发 REST**：后端已是新 sid → 401 `session_revoked`。前端 api.ts 兜底跳登录。
- **pubsub 丢消息 / WS 断线**：下次 REST 必然 401 `session_revoked`。不补发。
- **Redis flush**：所有在线用户下次请求 `session_revoked` → 强制重登。

## WebSocket: `/ws/user`

### 端点

`GET /ws/user?token=<access_token>`

### 握手

1. 提取 query token
2. `decode_token(token)` 失败或 `type != "access"` → close(4001, "Invalid token")
3. `HGET session:{user_id} sid` 不存在或不匹配 → close(4401, "Session revoked")
4. accept()
5. 订阅 Redis pubsub `user:{user_id}:events`

### 主循环

```python
while True:
    msg = await pubsub.get_message(timeout=30)
    if msg and msg["type"] == "message":
        data = json.loads(msg["data"])
        if data["type"] == "session_revoked" and data["sid"] == token_sid:
            await ws.send_json(data)
            await ws.close(code=4401)
            break
    else:
        await ws.send_json({"type": "ping"})
```

### Close Code 语义

| Code | 含义 | 前端响应 |
|---|---|---|
| `1000` / `1001` / `1006` | 正常/网络断开 | 指数退避重连 |
| `4001` | token 无效或过期 | refresh 后重连；refresh 失败降级为 4401 处理 |
| `4401` | **session_revoked** | **不重连**；模态 → 清 token → 跳登录 |

### 连接生命周期

- 前端登录成功或打开任何已登录页且无活跃 WS 时建立。
- Tab 隐藏不主动关闭（否则踢下线收不到）。
- Signout 主动 close(1000)。

### 共享 helper

`services/session.verify_session(token) -> (user_id, sid) | None`。`/ws/user`、`/ws/tasks/{task_id}` 和 `get_current_user` 三处共用。

## Frontend

### 目录

```
src/lib/auth.ts
src/lib/session.ts
src/components/SessionWatcher.tsx
src/components/SessionRevokedModal.tsx
```

### `lib/auth.ts`

职责：
- `getAccessToken()` / `getRefreshToken()` / `setTokens({access, refresh})` / `clearSession()`
- `refreshAccessToken()`：**single-flight**，并发调用 await 同一 Promise；成功写回 localStorage，失败清 session。

### `lib/session.ts`

模块级单例：
- `connect()` / `disconnect()` / `onRevoked(cb)`
- 连接 close 处理：
  - `4401` → 触发 `onRevoked`，禁止重连
  - `4001` → `refreshAccessToken()`；成功用新 token `connect()`；失败视同 4401
  - 其他 → 指数退避 [1s, 2s, 4s, 8s, …, cap 30s]，最多 10 次
- 心跳：被动，收到服务端 `{type:"ping"}` 即可

### `components/SessionWatcher.tsx`

挂在 `layout.tsx` 根节点。`useEffect`：
- 若无 token 直接 return（登录页不挂）
- `session.connect()`
- 订阅 `session.onRevoked(() => setShowModal(true))`
- 模态确认 → `clearSession()` → `window.location.href = "/login"`

### Revocation handler 单一入口

`lib/session.ts` 暴露一个模块级 `triggerRevocation()`：
- 内部维护 `revoked` flag，二次调用直接 no-op
- 触发注册到 `onRevoked` 的所有回调（即 SessionWatcher 弹模态）
- 被两处调用：(a) WS 收到 `session_revoked` 帧；(b) `api.ts` REST 401 `session_revoked` 或 refresh 降级路径。

这样 WS 与 REST 谁先到都走模态，不会静默跳转。

### `lib/api.ts` 401 分流改造

```
if (res.status === 401) {
  const body = await res.clone().json().catch(() => ({}));
  if (body.detail === "session_revoked") {
    triggerRevocation();              // 弹模态（首次）；模态确认后清 token+跳登录
    throw ...;
  }
  const ok = await tryRefresh();      // single-flight
  if (ok) return retry(request);      // 仅重试一次
  triggerRevocation();                 // refresh 失败降级：同走模态路径
  throw ...;
}
```

## Error Handling

| 情形 | 处理 |
|---|---|
| 登录时 Redis 不可达 | 500 `service_unavailable`；前端提示 |
| 鉴权时 Redis 不可达 | 503 `session_unavailable`；前端 toast，不清 token |
| WS 握手时 Redis 不可达 | close(1011)；前端按非 4401 退避重连 |
| Redis flush/重启 | 所有用户下次请求 `session_revoked` → 重登 |
| pubsub 丢消息 | 下次 REST 401 兜底，不补发 |
| 4001 → refresh → 再失败 | 等同 4401 处理，防死循环 |
| WS 与 REST 同时触发 revocation | `triggerRevocation()` 模块级 flag 保证模态只弹一次 |

## Testing Strategy

### 后端单元 — `tests/test_session_service.py`

使用 `fakeredis.aioredis` 注入。

1. `create_session` 覆盖旧 sid，TTL 正确
2. `verify_session` 匹配/不匹配/无 key 三种情形
3. `revoke_session` 同时 DEL + PUBLISH
4. pubsub 消息 schema（type, sid, ts）
5. TTL 边界

### 后端集成 — `tests/test_auth_session.py`

1. A login → B login → A 的 access 调任意受保护接口 返回 401 `session_revoked`
2. A login → B login → A 的 refresh 调 `/api/auth/refresh` 返回 401 `session_revoked`
3. 单设备 login → 所有接口正常
4. 同账号 B 二次 login → 第一次 token 失效、第二次有效
5. Redis 不可达：login 500；鉴权 503
6. Signout → 下次请求 401 `session_revoked`

### WS 集成 — `tests/test_ws_user.py`

使用 `TestClient.websocket_connect`。

1. token 无效 → close 4001
2. token 有效但 sid 过期 → close 4401
3. 握手成功订阅；调 `revoke_session()` → 收到 `session_revoked` 帧 + close 4401
4. 其他用户的 revoke 不影响本连接

### 前端单元（有测试基建才做）

1. 重连退避状态机：close(1006) × 3，断言 setTimeout 延迟 [1000, 2000, 4000]
2. close(4401) 不触发重连
3. close(4001) 触发一次 refresh

### 手动验证清单

1. 浏览器 X 登录 → 浏览器 Y 登录同账号 → X 在 1 秒内弹模态
2. X 在 Y 登录同时正发 REST → 该请求 401，X 被引导登录
3. Y signout → Y 跳登录；X 不受影响（早已被踢）
4. 拔网线 → 退避重连；恢复网后连接正常，未误踢
5. `docker-compose restart redis` → 所有用户被强制重登
6. 任务页 WS 与全站 WS 并存 → 被踢时两条都 close

### 回归

- 全量跑 `backend/tests/`
- 前端 `/login` → `/dashboard` → `/tasks/[id]` → `/tasks/[id]/chapters` 走一遍

## Configuration

复用现有配置，不新增：
- `settings.access_token_expire_minutes`
- `settings.refresh_token_expire_days`
- `settings.redis_url`

## Out of Scope / Future

- "我的登录设备"列表与单点移除
- 管理员踢人 API（仅保留 `services/session.revoke(user_id)` 函数钩子）
- 基于 device_id/fingerprint 的"同设备不互踢"
- 跨 tab `storage` 事件兜底（本期靠各 tab WS 自己 close 已足够）
