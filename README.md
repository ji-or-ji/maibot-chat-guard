# 聊天流准入（Chat Guard）

给麦麦补上「私聊 / 群聊 白名单 · 黑名单」这道闸。

SnowLuma 适配器（含上游最新 v1.3.3）只提供了 `ban_user_id` 用户黑名单和正则过滤，
没有聊天流级别的准入控制。换掉旧的 napcat-adapter 之后，原本的
`group_list_type = "whitelist"` 就失效了：所有群、所有私聊一律放行。
这个插件把这块能力补回来。

## 它做什么

挂在入站主链最前端（`chat.receive.before_process`），在消息被处理、回复、入库之前判断：

- 私聊按 QQ 号：黑名单拦截，或白名单只放行
- 群聊按群号：同上
- 可选正则：命中即丢弃，或只放行命中的

命中即中止，消息不会进入上下文、不会入库、也不会有任何回复。

## 默认值：全开放

两个名单区默认 `mode = "blacklist"`、`targets = []`，黑名单为空就等于谁都不拦。

这是刻意选的默认值。机器人存在的意义是能接住深夜找它说话的人，先设一道门等于
把初衷关掉。要收紧再填名单，不要反过来。

## 配置

```toml
[private]
enabled = true
mode = "blacklist"   # blacklist 名单内拦截；whitelist 只放行名单内
targets = []         # QQ 号

[group]
enabled = true
mode = "blacklist"
targets = []         # 群号

[ad_guard]
enabled = false
mode = "blacklist"
patterns = []        # 正则，忽略大小写
```

号码写 `123456`、`qq:123456`、`u123456` 都能识别，插件会统一成纯数字再比对。
`targets` 也支持逗号或换行分隔的字符串。

想把行为还原成以前的「只服务几个群」：

```toml
[group]
enabled = true
mode = "whitelist"
targets = ["1076711748", "837715340", "118781195"]
```

## 已知局限

- 被丢弃的消息不入库，事后查不到。需要「只入库不回」的场景请另找挂在回复前的闸。
- 通知类消息（戳一戳、撤回、禁言）不参与准入，始终放行。
- 插件只看 QQ 号 / 群号，不看 QQ 等级、是否好友，因为宿主传下来的消息载荷里没有这些字段。

## 安装

1. 把仓库放到 `MaiBot/plugins/maibot-chat-guard/`（或从插件中心安装）
2. 把 `config.example.toml` 复制为 `config.toml`
3. 重启或等插件运行时重载

首次启动日志会打印当前生效的名单模式：

```
聊天流准入已加载：私聊 blacklist(0) / 群聊 blacklist(0) / 广告正则 关闭
```

## 兼容性

- MaiBot 1.2.0 到 1.4.x（`host_application` 声明 `1.2.0`–`1.4.99`）
- SDK 2.0.0 到 2.24.x
- 在 MaiBot 1.4.10 + SnowLuma 适配器 1.1.8 + SDK 2.24.0 上实测通过

无任何出站能力，不发送消息、不调用模型，`capabilities` 为空。

## License

MIT
